"""Prepare offline Harbor task overlays with separate, bound agent and verifier images."""

import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path
from uuid import uuid4

REVISION = "12b7565679ce5006230b820666353673a133db93"
PYTHON_IMAGE = "python:3.13-slim-bookworm@sha256:a5a7017efc5969e00ae2b91c8eb0631049a569652aa4ffc4501769049ae45c72"
TASKS = tomllib.loads(Path(__file__).with_name("overlays.toml").read_text())
for program, digest in TASKS.pop("quixbugs-python").items():
    if not re.fullmatch(r"[a-z][a-z0-9_]*", program) or not re.fullmatch(
        r"[0-9a-f]{64}", digest
    ):
        raise ValueError(f"Invalid QuixBugs pin for {program}")
    TASKS["quix-" + program.replace("_", "-")] = {
        "package": f"quixbugs/python-{program}@sha256:{digest}",
        "artifacts": [f"/app/fixed_{program}.py"],
    }
OFFLINE_PIP = {"PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"}
NUMERICAL_THREADS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")
THREAD_VARIABLES = (*NUMERICAL_THREADS, "OMP_THREAD_LIMIT")
ORIGINAL = ("polyglot-c-py", "fix-git")
FOLLOWUP = ("log-summary-date-ranges", "cancel-async-tasks")
WORKDIR = {name: overlay.get("workdir", "/app") for name, overlay in TASKS.items()}
NATIVE_LAYOUT = "layout-config-recreation2"
WORKDIR[NATIVE_LAYOUT] = "/app"
# Explicitly limited to the Lab modules needed inside the task container.
CONTAINER_TOOL_MODULES = (
    "__init__.py",
    "call_budget.py",
    "strict_json.py",
    "tools/__init__.py",
    "tools/read_file.py",
    "tools/png_decoder.py",
    "tools/run_checks.py",
)
CONTROL_FILE = {
    name: overlay.get("control_file", Path(overlay["artifacts"][0]).name)
    for name, overlay in TASKS.items()
}


def sqlite_path_export(output="/app/.lab-path-sqlite3"):
    """Collect inside the agent only. A build outside PATH stays uninstalled."""
    return (
        f'set -eu; out={shlex.quote(output)}; '
        'test ! -e "$out"; test ! -L "$out"; '
        'if exe=$(command -v sqlite3) && test -f "$exe" && test -x "$exe"; then '
        'printf "%s\\n" "$exe"; cp -L -- "$exe" "$out"; sha256sum "$out"; fi'
    )


def offline_manifest(config, task, image_tag="1"):
    parsed = tomllib.loads(config)
    upstream = parsed["environment"]["docker_image"]
    if not upstream.startswith(f"alexgshaw/{task}:"):
        raise ValueError(f"Unexpected upstream image for {task}: {upstream}")
    if parsed.get("artifacts") != [] or "environment" in parsed["verifier"]:
        raise ValueError(f"Expected a legacy shared-environment manifest for {task}")
    replacements = {
        "allow_internet = true": "allow_internet = false",
        f'docker_image = "{upstream}"': f'docker_image = "harness078/{task}-agent:{image_tag}"',
    }
    for old, new in replacements.items():
        if config.count(old) != 1:
            raise ValueError(
                f"Unsupported upstream manifest for {task}: expected {old}"
            )
        config = config.replace(old, new)
    config += f'\n[verifier.environment]\ndocker_image = "harness078/{task}-verifier:{image_tag}"\nallow_internet = false\n'
    # Make structural changes explicit, including when upstream adds new sections.
    parsed["environment"].update(
        docker_image=f"harness078/{task}-agent:{image_tag}", allow_internet=False
    )
    parsed["verifier"]["environment"] = {
        "docker_image": f"harness078/{task}-verifier:{image_tag}",
        "allow_internet": False,
    }
    # Runtime defaults only. Image builds can still fetch pinned dependencies,
    # staged wheels remain available and the network sandbox is independent.
    defaults = OFFLINE_PIP.copy()
    if threads := TASKS[task].get("numerical_threads"):
        if threads != parsed["environment"].get("cpus"):
            raise ValueError(f"Review numerical thread defaults for {task}")
        defaults.update(dict.fromkeys(NUMERICAL_THREADS, str(threads)))
    # Tesseract can create an OpenMP team despite OMP_NUM_THREADS=1.
    if "tesseract-ocr" in TASKS[task].get("apt", []):
        if parsed["environment"].get("cpus") != 1:
            raise ValueError(f"Review OCR thread defaults for {task}")
        defaults["OMP_THREAD_LIMIT"] = "1"
    for section, environment in (
        ("environment.env", parsed["environment"]),
        ("verifier.environment.env", parsed["verifier"]["environment"]),
    ):
        header = f"[{section}]"
        if "env" not in environment:
            config += f"\n{header}\n"
            environment["env"] = {}
        additions = ""
        for key, value in defaults.items():
            if key not in environment["env"]:
                environment["env"][key] = value
                additions += f'\n{key} = "{value}"'
        config = config.replace(header, header + additions, 1)
    if tomllib.loads(config) != parsed:
        raise ValueError(f"Unexpected manifest changes for {task}")
    return config


def offline_verifier(script, extra=(), *, task=None):
    if task == "headless-terminal":
        vim = "# Install curl\napt-get update\napt-get install -y vim\n"
        pip = "pip install pytest==8.4.1 requests==2.32.5 pytest-json-ctrf==0.3.5\n"
        if (
            list(extra) != ["requests==2.32.5"]
            or script.count(vim) != 1
            or script.count(pip) != 1
        ):
            raise ValueError("Unexpected headless terminal verifier setup")
        return script.replace(vim, "").replace(pip, "")

    if task == "largest-eigenval":
        # largest-eigenval already uses the image interpreter. Keep the exact
        # pytest invocation, timing checks and reward handling.
        install = (
            "pip install pytest==8.4.1 pytest-json-ctrf==0.3.5 --break-system-packages"
        )
        if script.splitlines().count(install) != 1 or extra:
            raise ValueError("Unexpected system pytest installer")
        return script.replace(install + "\n", "")

    # Remove only the admitted upstream installer. Preserve task-specific setup,
    # pytest arguments, working-directory checks and the original reward logic.
    # The extract-elf base already supplies gcc and Node to both stages.
    packages, comment = {
        "merge-diff-arc-agi-task": ("curl git", "curl and git"),
        "extract-elf": ("curl gcc", "curl and gcc (gcc needed for compiling new.c in tests)"),
        "make-mips-interpreter": ("curl python3-pillow", "curl"),
        "modernize-scientific-stack": ("curl", "curl if not already available"),
        "pytorch-model-cli": ("curl ffmpeg libsm6 libxext6", "curl"),
    }.get(task, ("curl", "curl"))
    bootstrap = (
        f"# Install {comment}\napt-get update\n"
        f"apt-get install -y {packages}\n\n"
        "# Install uv\ncurl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh\n"
    )
    installer = re.escape(bootstrap) + r"\n?source \$HOME/\.local/bin/env\n"
    script, removed = re.subn(installer, "", script)
    options = []
    pins = ["pytest==8.4.1", *extra]
    if task == "pytorch-model-cli":
        options = [
            "--index https://download.pytorch.org/whl/cpu",
            "--index-strategy unsafe-best-match",
        ]
        pins = [*extra, "pytest==8.4.1"]
    uvx = " \\\n  ".join(
        [
            "uvx",
            *options,
            "-p 3.13",
            *(f"-w {pin}" for pin in pins),
            "-w pytest-json-ctrf==0.3.5",
            "pytest",
        ]
    )
    expected = 0 if task == "reshard-c4-data" else 1
    if removed != expected or script.count(uvx) != 1:
        raise ValueError(
            "Unknown verifier installer or dependency set; review the upstream test.sh"
        )
    return script.replace(uvx, "/usr/local/bin/python3.13 -m pytest")


def prepare(root, tasks=ORIGINAL):
    checkout = root / "upstream"

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", checkout, *args], text=True
        ).strip()

    if git("rev-parse", "HEAD") != REVISION or git("status", "--porcelain"):
        raise ValueError("Use a clean checkout of the pinned task revision")
    for task in tasks:
        prepare_task(root, task, checkout / "tasks" / task)


SERVICE_INIT = "services:\n  main:\n    init: true\n"
AGENT_COMPOSE = Path("environment/docker-compose.yaml")
VERIFIER_COMPOSE = Path("tests/docker-compose.yaml")
# Keep the task's CPU and memory settings. Count processes and threads
# together in the main service, regardless of their real user IDs.
AGENT_PIDS = 128
BOUNDED_AGENT = SERVICE_INIT + f"    pids_limit: {AGENT_PIDS}\n"
VERIFIER_CPUS = 2
VERIFIER_GIB = 4
VERIFIER_PIDS = 256
BOUNDED_VERIFIER = (
    SERVICE_INIT
    + f"""    cpus: {VERIFIER_CPUS}
    mem_limit: {VERIFIER_GIB}g
    memswap_limit: {VERIFIER_GIB}g
    pids_limit: {VERIFIER_PIDS}
"""
)


COMPOSE_POLICY = {AGENT_COMPOSE: BOUNDED_AGENT, VERIFIER_COMPOSE: BOUNDED_VERIFIER}


def compose_updates(source, verifier):
    """Only upgrade known Lab overlays. Never overwrite task-defined services."""
    if any(
        key in verifier for key in ("cpus", "memory_mb", "memory", "gpus", "storage_mb")
    ):
        raise ValueError("Verifier already defines custom resources")
    updates = {}
    for path, policy in COMPOSE_POLICY.items():
        target = source / path
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError(f"Unexpected Compose file: {target}")
        if target.exists():
            content = target.read_bytes()
            if content == policy.encode():
                continue
            if content != SERVICE_INIT.encode():
                raise ValueError(f"Task already defines custom services in {path}")
        updates[str(path)] = policy
    return updates


def preparation_derivation(source, bindings, updates):
    """Reconstruct the published receipt from original files and transfer bindings."""

    def digest(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    return {
        "revision": "container-init-v3",
        "original_prepared_files_sha256": {
            p.relative_to(source).as_posix(): digest(p)
            for p in sorted(source.rglob("*"))
            if p.is_file()
        },
        "updated_files_sha256": {
            path: hashlib.sha256(policy.encode()).hexdigest()
            for path, policy in updates.items()
        },
        "binding_sha256": {
            name: digest(bindings / name)
            for name in ("images.json", "overlay.json")
            if (bindings / name).is_file()
        },
    }


def add_exact_preparation_argument(parser):
    parser.add_argument(
        "--exact-preparation",
        action="store_true",
        help="Reproduce a historical task on its exact container preparation",
    )


def check_preparation_reuse(root, task, exact_preparation=False):
    """Keep historical reproductions explicit and upgrade before loading weights."""
    if exact_preparation or task not in TASKS:
        return
    if not compose_updates(root / "prepared" / task, {}):
        return
    raise ValueError(
        f"{task} lacks the current Lab container policy. Prepare a fresh root or "
        f"upgrade a standard Lab preparation with\n"
        f'poe harbor-setup "$NEW_ROOT" {shlex.quote(task)} '
        f"--upgrade-verifier-from {shlex.quote(str(root))}\n"
        "For deliberate historical reproduction pass --exact-preparation."
    )


def upgrade_preparation(root, task, source_root):
    """Derive a runnable preparation from trusted Lab inputs and retained images."""
    source = (source_root / "prepared" / task).resolve(strict=True)
    source_build = source_root / "build" / task
    dest = root / "prepared" / task
    build = root / "build" / task
    if dest.exists() or build.exists() or root.resolve().is_relative_to(source):
        raise ValueError(f"Choose a fresh destination for {task}")
    if any(
        p.is_symlink() or not (p.is_file() or p.is_dir()) for p in source.rglob("*")
    ):
        raise ValueError(f"Unexpected entry in {source}")
    manifest = tomllib.loads((source / "task.toml").read_text())
    agent = manifest["environment"]
    verifier = manifest["verifier"].get("environment", {})
    if (
        agent.get("allow_internet") is not False
        or verifier.get("allow_internet") is not False
        or not verifier.get("docker_image")
        or agent["docker_image"] == verifier["docker_image"]
    ):
        raise ValueError(f"Expected separate offline environments in {source}")
    updates = compose_updates(source, verifier)
    if not updates:
        raise ValueError("Preparation already defines the current Lab container policy")

    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        staged = Path(tmp) / "prepared"
        shutil.copytree(source, staged)
        bindings = Path(tmp) / "build"
        bindings.mkdir()
        shutil.copy2(source_build / "images.json", bindings / "images.json")
        if (source_build / "overlay.json").exists():
            shutil.copy2(source_build / "overlay.json", bindings / "overlay.json")
        receipt = preparation_derivation(staged, bindings, updates)
        for path, policy in updates.items():
            (staged / path).parent.mkdir(exist_ok=True)
            (staged / path).write_text(policy)
        (bindings / "derivation.json").write_text(json.dumps(receipt, indent=2) + "\n")
        build.parent.mkdir(exist_ok=True)
        dest.parent.mkdir(exist_ok=True)
        bindings.rename(build)
        try:
            staged.rename(dest)
        except OSError:
            build.rename(bindings)
            raise


def prepare_task(root, task, source, *, stage_wheels=False):
    if "package" in TASKS[task]:
        if stage_wheels:
            raise ValueError("Package overlays use preinstalled dependencies")
        if __package__:
            from . import answer_file, quixbugs
        else:
            import answer_file, quixbugs

        started = time.monotonic()
        dest = root / "prepared" / task
        build = root / "build" / task
        tag = uuid4().hex
        names = image_names(task, tag)
        adapter = quixbugs if TASKS[task]["package"].startswith("quixbugs/") else answer_file
        config = adapter.stage(source, dest, build, TASKS[task], names)
        install_policies(dest)
        info = resolve_image(adapter.BASE)
        build_images(task, build, dest, names, config, adapter.BASE, started, info["Id"])
        return
    prepare_terminal_task(root, task, source, stage_wheels=stage_wheels)


def resolve_image(base):
    # Resolve the immutable reference before using any task image metadata.
    if subprocess.run(
        ["docker", "image", "inspect", base],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode:
        subprocess.run(["docker", "pull", base], check=True)
    info = json.loads(subprocess.check_output(["docker", "image", "inspect", base]))[0]
    # Docker records repository@digest without the optional descriptive tag.
    ref = re.sub(r":[^/:@]+@", "@", base)
    if ref not in info["RepoDigests"]:
        raise ValueError(f"Unexpected image digest for {base}")
    return info


def image_names(task, tag):
    return {role: f"harness078/{task}-{role}:{tag}" for role in ("agent", "verifier")}


def install_policies(dest):
    for path, policy in compose_updates(dest, {}).items():
        (dest / path).parent.mkdir(exist_ok=True)
        (dest / path).write_text(policy)


def parallelism_images(task, build, base, agent_stage):
    """Supply the upstream CPU APIs to both empty Ubuntu environments."""
    packages = ["torch"]
    if task == "torch-pipeline-parallelism":
        packages.append("transformers")
    stages = [f"FROM {PYTHON_IMAGE} AS deps\n"]
    for name in packages:
        lock = Path(__file__).with_name(f"{name}-parallel-linux-amd64.txt")
        shutil.copyfile(lock, build / lock.name)
        stages.append(
            f"COPY {lock.name} /tmp/runtime.lock\n"
            "RUN python -m pip install --only-binary=:all: --require-hashes "
            "--no-deps --no-cache-dir -r /tmp/runtime.lock && python -m pip check\n"
        )
    # No GPU or external network is needed for the local Gloo process groups.
    stages.append(
        f"FROM {base} AS runtime\n"
        "COPY --from=deps /usr/local /usr/local\n"
        "RUN apt-get update && apt-get install -y --no-install-recommends "
        "libexpat1 libsqlite3-0 libgomp1 libffi8 libbz2-1.0 libssl3t64 "
        "&& rm -rf /var/lib/apt/lists/* && ldconfig\n"
        "RUN --network=none python -c 'import torch; assert torch.distributed.is_gloo_available()'\n"
    )
    if "transformers" in packages:
        stages.append("RUN --network=none python -c 'from transformers import LlamaForCausalLM'\n")
    stages.append(agent_stage.replace(f"FROM {base} AS agent", "FROM runtime AS agent"))
    stages.append(
        "FROM runtime AS verifier\n"
        "RUN python -m pip install --only-binary=:all: --no-cache-dir "
        "pytest==8.4.1 pytest-json-ctrf==0.3.5\n"
        "COPY tests /tests\n"
    )
    return "".join(stages)


def prepare_terminal_task(root, task, source, *, stage_wheels):
    started = time.monotonic()
    overlay = TASKS[task]
    verifier = offline_verifier(
        (source / "tests/test.sh").read_text(),
        overlay.get("verifier_extra", ()),
        task=task,
    )
    if stage_wheels and not overlay.get("pip"):
        raise ValueError(f"No wheel dependencies declared for {task}")
    # A fresh experiment must leave all earlier preparations runnable.
    image_tag = uuid4().hex
    config = offline_manifest((source / "task.toml").read_text(), task, image_tag)
    base = f"alexgshaw/{task}@sha256:{overlay['digest']}"
    info = resolve_image(base)
    workdir = info["Config"]["WorkingDir"]
    if workdir != WORKDIR[task]:
        raise ValueError(
            f"Unexpected image digest or working directory for {task}: {workdir}"
        )

    dest = root / "prepared" / task
    shutil.copytree(source, dest)
    build = root / "build" / task
    shutil.copytree(source / "tests", build / "tests")
    install_policies(dest)
    apt = " ".join(["tmux", "asciinema", *overlay.get("apt", [])])
    wheels = " ".join(overlay.get("pip", []))
    agent_dependencies = (
        f"RUN python -m pip install --no-cache-dir {wheels}\n" if wheels else ""
    )
    if stage_wheels:
        agent_dependencies = (
            f"RUN python -m pip download --no-cache-dir --only-binary=:all: --dest /opt/wheels {wheels}\n"
            "ENV PIP_NO_INDEX=1 PIP_FIND_LINKS=/opt/wheels\n"
        )
    if task == "build-pmars":
        oracle = dest / "solution/solve.sh"
        script = oracle.read_text()
        start = "# Enable deb-src for stable"
        end = "# Fetch Debian's pmars source"
        if script.count(start) != 1 or script.count(end) != 1 or script.index(start) >= script.index(end):
            raise ValueError("Unexpected pMARS oracle bootstrap")
        oracle.write_text(script[:script.index(start)] + script[script.index(end):])
        agent_dependencies = Path(__file__).with_name("pmars-source.Dockerfile").read_text()
    if task == "sqlite-with-gcov":
        # Match the oracle toolchain offline, without supplying a working CLI.
        oracle = dest / "solution/solve.sh"
        script = oracle.read_text()
        for command in (
            "apt-get update",
            "apt-get install -y fossil",
            "DEBIAN_FRONTEND=noninteractive apt-get -y install tzdata",
            "apt-get install -y gcc jimsh tclsh make",
        ):
            if script.splitlines().count(command) != 1:
                raise ValueError("Unexpected SQLite oracle setup")
            script = script.replace(command + "\n", "")
        oracle.write_text(script)
        agent_dependencies = (
            "RUN ! command -v sqlite3 && cd /app && "
            "sha256sum -c vendor/sqlite-fossil-release.tar.gz.sha256\n"
            # Keep system directories root-owned. Only the task account needs
            # a persistent install location. System commands take precedence.
            "RUN install -d -o 10001 -g 10001 -m 755 /opt/local-bin\n"
            "ENV PATH=\"$PATH:/opt/local-bin\"\n"
        )
        # Harbor filters symlinks outside a transferred tree. Restore only
        # the executable collected from an actual PATH lookup in the agent.
        verifier = (
            "#!/bin/bash\n"
            "if test -f /app/.lab-path-sqlite3 && test -x /app/.lab-path-sqlite3; then\n"
            "  install -m 755 /app/.lab-path-sqlite3 /usr/local/bin/sqlite3 || exit 1\n"
            "fi\n" + verifier
        )
    if task == "chess-best-move":
        # Ubuntu's externally managed Python already has the board renderer.
        # Move the pinned oracle installs to build time for every offline solver.
        oracle = dest / "solution/solve.sh"
        script = oracle.read_text()
        pip = "pip3 install numpy==2.3.2 python-chess==1.2.0 --break-system-packages"
        install = f"apt install -y stockfish\n{pip}\n"
        if script.count(install) != 1:
            raise ValueError("Unexpected chess oracle installation step")
        oracle.write_text(script.replace(install, ""))
        agent_dependencies = (
            f"RUN {pip} && test -x /usr/games/stockfish && "
            "python3 -c 'import chess.engine, numpy, PIL'\n"
        )
    if task == "bn-fit-modify":
        # Stage the oracle's exact R package before disconnecting the workspace.
        oracle = dest / "solution/solve.sh"
        script = oracle.read_text()
        install = (
            'R -e \'if (!require("remotes")) install.packages("remotes"); '
            'remotes::install_version("remotes", version = "2.5.0"); '
            'remotes::install_version("bnlearn", version = "4.9")\''
        )
        if script.count(install) != 1:
            raise ValueError("Unexpected bnlearn oracle installation step")
        oracle.write_text(script.replace(install, ""))
        agent_dependencies = (
            "ADD --checksum=sha256:5159ab0e4b4785ce830726284bdd52d8e1e444a34109b657d022c07b14449227 "
            "https://cran.r-project.org/src/contrib/Archive/bnlearn/bnlearn_4.9.tar.gz /tmp/bnlearn.tar.gz\n"
            "RUN --network=none R CMD INSTALL /tmp/bnlearn.tar.gz && rm /tmp/bnlearn.tar.gz\n"
        )
    verifier_setup = ""
    if task == "reshard-c4-data":
        # datasets resolves the local directory before consulting the Hub.
        # Only the verifier gets the held-out shard. Keep upstream pytest intact.
        shard = "en/c4-train.00009-of-01024.json.gz"
        verifier_setup = (
            "ENV HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 UV_OFFLINE=1\n"
            "ADD --checksum=sha256:807a548efbb10153c9eff0df5733a97a1b51ab1743242530de1b02a8ea17ace7 "
            "https://huggingface.co/datasets/allenai/c4/resolve/"
            f"1588ec454efa1a09f29cd18ddd04fe05fc8653a2/{shard} /app/allenai/c4/{shard}\n"
        )
        agent_dependencies = "ENV UV_OFFLINE=1\n"
        with (dest / "instruction.md").open("a") as brief:
            brief.write(
                "\nThe Lab runs offline. A fresh verifier receives compress.py, "
                "decompress.py, pyproject.toml and uv.lock if present. "
                "Keep all required changes in those files.\n"
            )
    if task == "sqlite-with-gcov":
        verifier_setup = "RUN ! command -v sqlite3 && test ! -e /app/sqlite\n"
    if task == "headless-terminal":
        verifier_setup = (
            "RUN apt-get update && apt-get install -y --no-install-recommends vim "
            "&& rm -rf /var/lib/apt/lists/*\n"
        )
    if task == "adaptive-rejection-sampler":
        # Upstream ships its sealed answer in the image. Mount it only for
        # the oracle and give both offline stages the same R installation.
        archive = "protected.tar.gz.enc"
        shutil.move(dest / "environment" / archive, dest / "solution" / archive)
        oracle = dest / "solution/solve.sh"
        script = oracle.read_text()
        install = "apt-get update\napt-get install -y openssl\n"
        copy = f"cp {archive} /app/"
        if script.count(install) != 1 or script.count(copy) != 1:
            raise ValueError("Unexpected sampler oracle setup")
        oracle.write_text(
            script.replace(install, "").replace(copy, f"cp /solution/{archive} /app/")
        )
        agent_dependencies = f"RUN rm /protected/{archive} && Rscript --version\n"
        verifier_setup = (
            f"RUN rm /protected/{archive} && apt-get update && "
            "DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends r-base-core "
            "&& rm -rf /var/lib/apt/lists/*\n"
        )
    if task == "financial-document-processor":
        # Use the upstream Python pins for all solvers. Only transferred
        # directories may determine which original files remain in place.
        oracle = dest / "solution/solve.sh"
        script = oracle.read_text()
        install = "apt-get update && apt-get install -y tesseract-ocr\n"
        run = "uv run document_processor.py"
        if script.count(install) != 1 or script.count(run) != 1:
            raise ValueError("Unexpected document processor oracle setup")
        oracle.write_text(script.replace(install, "").replace(run, "python document_processor.py"))
        agent_dependencies = (
            "COPY --from=ocr /usr/local /usr/local\nRUN ldconfig && python -c 'import cv2, pymupdf, pytesseract'\n"
        )
        verifier_setup = "RUN rm -r /app/documents\n"
    if task == "tune-mjcf":
        # The integrity test must see deletions as well as edits.
        verifier_setup = "RUN rm /app/model_ref.xml\n"
    if task == "pytorch-model-cli":
        oracle = dest / "solution/solve.sh"
        script = oracle.read_text()
        for install in (
            "pip install torch==2.7.0 --index-url https://download.pytorch.org/whl/cpu\npip install numpy\n",
            "apt-get update\napt-get install -y build-essential\n",
        ):
            if script.count(install) != 1:
                raise ValueError("Unexpected MNIST oracle setup")
            script = script.replace(install, "")
        oracle.write_text(script)
        lock = "torch-parallel-linux-amd64.txt"
        shutil.copyfile(Path(__file__).with_name(lock), build / lock)
        agent_dependencies = (
            f"COPY {lock} /tmp/runtime.lock\n"
            "RUN python -m pip install --only-binary=:all: --require-hashes "
            "--no-deps --no-cache-dir -r /tmp/runtime.lock && python -m pip check\n"
        )
    if task == "pytorch-model-recovery":
        # Grade the submitted weights against the private reference. Keep the
        # original dataset, independent of the working copy used for training.
        verifier_setup = "RUN rm /app/weights.pt\n"
    if task == "make-mips-interpreter":
        # The upstream solution loads a generated companion file. Make the
        # separate verifier's transfer boundary explicit for all runners.
        entry, companion = overlay["artifacts"]
        with (dest / "instruction.md").open("a") as brief:
            brief.write(
                f"\nThe offline verifier runs node vm.js in a fresh copy of /app. "
                f"It receives {entry} and, if present, {companion}. "
                "Keep all required changes in those files.\n"
            )
    if task == "merge-diff-arc-agi-task":
        # Harbor copies the submitted repository across container UIDs.
        verifier_setup = (
            "RUN apt-get update && apt-get install -y --no-install-recommends git "
            "&& rm -rf /var/lib/apt/lists/* && git config --system --add safe.directory /app/repo\n"
        )
    if task == "overfull-hbox":
        # The upstream fixture reinstalls the compiler offline. Preserve its exact
        # installed version and leave all three graded files to artifact transfer.
        verifier_setup = (
            "RUN apt-get update && cd /var/cache/apt/archives && "
            "apt-get download texlive-latex-base=$(dpkg-query -W -f='${Version}' texlive-latex-base) && "
            "rm -f /app/input.tex /app/main.tex /app/synonyms.txt\n"
        )
    if task == "circuit-fibsqrt":
        # Keep the example circuit in the agent only. The verifier compiles
        # its own simulator and must observe a missing submission as missing.
        verifier_setup = "RUN rm /app/gates.txt\n"
    if task == "llm-inference-batching-scheduler":
        # The upstream integrity check must see the files left by the agent.
        verifier_setup = (
            "RUN rm /app/task_file/input_data/requests_bucket_1.jsonl "
            "/app/task_file/input_data/requests_bucket_2.jsonl\n"
        )
    if task == "winning-avg-corewars":
        # The integrity check must see missing opponents as well as changed ones.
        verifier_setup = "RUN rm -r /app/warriors\n"
    if task == "constraints-scheduling":
        # A missing or changed calendar must be graded as the agent left it.
        verifier_setup = "RUN rm /app/alice_calendar.ics /app/bob_calendar.ics /app/carol_calendar.ics\n"
    agent_stage = (
        f"FROM {base} AS agent\n"
        f"RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends {apt} && rm -rf /var/lib/apt/lists/*\n"
        f"{agent_dependencies}"
    )
    # The generic verifier installs the same pins accepted by offline_verifier.
    # Tasks with dedicated wheelhouses replace this stage below.
    pytest_deps = " ".join(
        ["pytest==8.4.1", "pytest-json-ctrf==0.3.5", *overlay.get("verifier_extra", ())]
    )
    dockerfile = (
        f"{agent_stage}"
        f"FROM {PYTHON_IMAGE} AS deps\n"
        f"RUN python -m pip install --no-cache-dir {pytest_deps}\n"
        f"FROM {base} AS verifier\nCOPY --from=deps /usr/local /usr/local\n"
        f"{verifier_setup}"
        "RUN ldconfig\nCOPY tests /tests\n"
    )
    if task == "modernize-scientific-stack":
        # Keep the verifier's scientific stack separate from the older agent
        # libraries. Neither alternative dependency file exists in the starter.
        dockerfile = (
            agent_stage
            + f"FROM {PYTHON_IMAGE} AS verifier\n"
            f"RUN python -m pip install --only-binary=:all: --no-cache-dir {pytest_deps}\n"
            "WORKDIR /app\n"
            "COPY --from=agent /app/climate_analyzer /app/climate_analyzer\n"
            "COPY tests /tests\n"
        )
    if task == "financial-document-processor":
        dockerfile = (
            f"FROM {PYTHON_IMAGE} AS ocr\n"
            "RUN python -m pip install --only-binary=:all: --no-cache-dir "
            "numpy==2.3.2 opencv-python==4.11.0.86 packaging==25.0 pandas==2.3.2 "
            "pillow==11.3.0 pymupdf==1.25.2 pytesseract==0.3.13 "
            "python-dateutil==2.9.0.post0 pytz==2025.2 six==1.17.0 tzdata==2025.2\n"
            + dockerfile
        )
    if task in ("torch-tensor-parallelism", "torch-pipeline-parallelism"):
        dockerfile = parallelism_images(task, build, base, agent_stage)
    if task == "pytorch-model-cli":
        # The oracle and verifier pin different CPU torch versions. Only the
        # verifier gets the dataset, staged before networking is disabled.
        dockerfile = (
            agent_stage + f"FROM {base} AS verifier\n"
            + Path(__file__).with_name("mnist-verifier.Dockerfile").read_text()
            + f"RUN python -m pip install --only-binary=:all: --no-cache-dir {pytest_deps} && python -m pip check\n"
            "RUN --network=none python -c 'import cv2, torchvision; "
            "torchvision.datasets.MNIST(\"./data\", train=False, download=True)'\n"
            "COPY tests /tests\n"
        )
    if task in ("video-processing", "pytorch-model-recovery"):
        # Keep the base image's native dependencies (OpenCV libraries or CPU
        # torch). Installing in a blank stage would pull a separate CUDA stack.
        pins = " ".join(overlay["verifier_extra"])
        dockerfile = (
            f"{agent_stage}"
            f"FROM {base} AS verifier\n"
            f"{verifier_setup}"
            "RUN python -m pip install --no-cache-dir --only-binary=:all: "
            f"pytest==8.4.1 pytest-json-ctrf==0.3.5 {pins}\n"
            "COPY tests /tests\n"
        )
    if task == "largest-eigenval":
        # System installs cannot follow the module into the clean verifier.
        instruction = dest / "instruction.md"
        original = instruction.read_text()
        permission = (
            "You may install system-wide python packages or even use other languages, "
            "but the entrypoint must be a Python function in /app/eigen.py."
        )
        if original.count(permission) != 1 or overlay["artifacts"] != ["/app/eigen.py"]:
            raise ValueError(
                "Review eigenvalue delivery instructions against the overlay"
            )
        instruction.write_text(
            original.replace(
                permission,
                "This offline run transfers only /app/eigen.py to a fresh verifier. "
                "Keep the entrypoint a Python function in that file. Both environments "
                "have the same preinstalled numerical packages. Network downloads are "
                "unavailable. Extra files and packages installed during your attempt stay "
                "in the task container.",
            )
        )
        # Install the oracle library offline for everyone. Match the upstream
        # interpreter and NumPy build on both sides of the timing comparison.
        lock = Path(__file__).with_name("eigen-verifier-linux-amd64.txt")
        shutil.copyfile(lock, build / "requirements.lock")
        dockerfile = (
            f"FROM {base} AS runtime\n"
            "RUN --mount=type=bind,source=requirements.lock,target=/requirements.lock "
            "grep -E '^(cmeel|cmeel-boost|eigenpy|numpy)==' /requirements.lock > /tmp/runtime.lock && "
            "python -m pip install --no-cache-dir --only-binary=:all: --require-hashes "
            "-r /tmp/runtime.lock && rm /tmp/runtime.lock && python -c 'import eigenpy'\n"
            + agent_stage.replace(f"FROM {base} AS agent", "FROM runtime AS agent")
            + "FROM runtime AS verifier\n"
            "RUN --mount=type=bind,source=requirements.lock,target=/requirements.lock "
            "python -m pip install --no-cache-dir --only-binary=:all: --require-hashes "
            "-r /requirements.lock && rm /app/eigen.py /app/eval.py\n"
            "COPY tests /tests\n"
        )
    if task == "query-optimize":
        # This upstream test reads only image fixtures. Certify it before removing the
        # image database so that runtime checks always see the transferred database.
        fixed_check = "test_compare_golden_vs_my_sql_query_correctness"
        node = f"/tests/test_outputs.py::{fixed_check}"
        receipt = "/opt/query-optimize-fixtures.sha256"
        dockerfile += (
            f"RUN --network=none /usr/local/bin/python3.13 -m pytest -q -p no:cacheprovider {node} "
            f"&& sha256sum /app/oewn.sqlite /app/my-sql-query.sql /tests/golden.sql /tests/test_outputs.py > {receipt} "
            "&& rm /app/oewn.sqlite\n"
        )
        pytest = "/usr/local/bin/python3.13 -m pytest"
        if verifier.count(pytest) != 1:
            raise ValueError("Expected one query-optimize pytest invocation")
        verifier = verifier.replace(
            pytest,
            "reference_args=()\n"
            f"if sha256sum --check --status {receipt}; then\n"
            f"  echo 'Build-verified reference check: {fixed_check} (matching fixture hashes)'\n"
            f"  reference_args=(-k 'not {fixed_check}')\n"
            "fi\n"
            f'{pytest} "${{reference_args[@]}}"',
        )
    if task in (
        "multi-source-data-merger",
        "sparql-university",
        "distribution-search",
        "portfolio-optimization",
    ):
        if task == "multi-source-data-merger":
            lock_name = "merger-verifier-linux-amd64.txt"
            agent_stage = (
                f"FROM {base} AS agent\nRUN command -v tmux && command -v asciinema\n"
            )
        elif task == "portfolio-optimization":
            # The submitted binary uses the pinned CPython 3.13 Linux amd64 ABI.
            # No starter files or build outputs may mask a missing submission.
            lock_name = "portfolio-verifier-linux-amd64.txt"
        elif task == "distribution-search":
            # Keep the upstream NumPy/SciPy pair in the agent. The verifier
            # specifies another NumPy version and needs only the submitted array.
            lock_name = "distribution-verifier-linux-amd64.txt"
        else:
            lock_name = "sparql-verifier-linux-amd64.txt"
            # Share the same pure-Python query engine across all offline agents.
            # Solver images contain neither the upstream tests nor their data.
            agent_stage = (
                f"FROM {PYTHON_IMAGE} AS querytools\n"
                "COPY requirements.lock /requirements.lock\n"
                "RUN grep -E '^(rdflib|pyparsing)==' /requirements.lock > /query.lock && "
                "python -m pip install --no-cache-dir --require-hashes --only-binary=:all: "
                "--no-compile --target /querylib -r /query.lock && rm -rf /querylib/bin\n"
                f"FROM {base} AS agent\n"
                f"RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends {apt} && rm -rf /var/lib/apt/lists/*\n"
                "COPY --from=querytools /querylib /usr/lib/python3/dist-packages/\n"
                "RUN python3 -c 'import rdflib; assert rdflib.__version__ == \"7.1.4\"'\n"
            )
        shutil.copyfile(
            Path(__file__).with_name(lock_name), build / "requirements.lock"
        )
        dockerfile = (
            f"{agent_stage}"
            f"FROM {PYTHON_IMAGE} AS wheels\n"
            "COPY requirements.lock /requirements.lock\n"
            "RUN python -m pip download --no-cache-dir --only-binary=:all: --require-hashes "
            "--dest /wheelhouse -r /requirements.lock\n"
            f"FROM {PYTHON_IMAGE} AS verifier\n"
            "COPY --from=wheels /requirements.lock /requirements.lock\n"
            "RUN --network=none --mount=type=bind,from=wheels,source=/wheelhouse,target=/wheelhouse "
            "python -m pip install --no-cache-dir --no-index --only-binary=:all: --require-hashes "
            "--find-links /wheelhouse -r /requirements.lock\n"
            "WORKDIR /app\nCOPY tests /tests\n"
        )
    (build / "Dockerfile").write_text(dockerfile)
    if task == "log-summary-date-ranges":
        # The oracle needs grep and coreutils, already available offline.
        oracle = dest / "solution/solve.sh"
        install = "apt-get update && apt-get install -y grep coreutils"
        assert oracle.read_text().count(install) == 1
        oracle.write_text(
            oracle.read_text().replace(install, "command -v grep date find >/dev/null")
        )
    if task == "merge-diff-arc-agi-task":
        oracle = dest / "solution/solve.sh"
        install = "apt-get update\napt-get install -y git"
        script = oracle.read_text()
        if script.count(install) != 1:
            raise ValueError("Unexpected Git oracle installation step")
        oracle.write_text(script.replace(install, "git --version"))
    if task == "cobol-modernization":
        # The pinned upstream image already supplies the COBOL compiler.
        oracle = dest / "solution/solve.sh"
        install = "apt-get update && apt-get install -y gnucobol3"
        script = oracle.read_text()
        if script.count(install) != 1:
            raise ValueError("Unexpected COBOL oracle installation step")
        oracle.write_text(script.replace(install, "cobc --version"))
    (build / "tests/test.sh").write_text(verifier)
    build_images(
        task,
        build,
        dest,
        image_names(task, image_tag),
        config,
        base,
        started,
        info["Id"],
    )


def build_images(task, build, dest, names, config, base, started, base_id):
    images = {}
    for role, image in names.items():
        subprocess.run(
            ["docker", "build", "--target", role, "-t", image, build], check=True
        )
        images[role] = subprocess.check_output(
            ["docker", "image", "inspect", "-f", "{{.Id}}", image], text=True
        ).strip()
    (build / "images.json").write_text(json.dumps(images, indent=2) + "\n")
    (dest / "task.toml").write_text(config)
    (build / "overlay.json").write_text(
        json.dumps(
            {
                "image": base,
                "id": base_id,
                "workdir": WORKDIR[task],
                "trial_artifacts": TASKS[task]["artifacts"],
                **({"one_of": TASKS[task]["one_of"]} if "one_of" in TASKS[task] else {}),
                "prepare_seconds": time.monotonic() - started,
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    prepare(Path(sys.argv[1]).resolve(), sys.argv[2:] or ORIGINAL)
