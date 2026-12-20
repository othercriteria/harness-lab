"""Pinned original-image layout smoke on the pinned Harbor controller."""

import hashlib
import json
import subprocess
from pathlib import Path

from harbor.environments.docker.docker import DockerEnvironment
from harbor.publisher.packager import Packager

FILES = Path(__file__).parent / "native-layout"
DIGEST = "b894daadcf180377a644232c646f4baf9b9045c957672bc76ed5607094e9fa56"
IMAGES = {
    "agent": "sha256:94bae8fb705be000efe1ed75ac910dbbcc664f398bd7f0474e3cbe3a07b41f21",
    "verifier": "sha256:af5a68e3c6b2e55aee08761211a3b6519618050a670d140a8282e3e36dd95350",
}


def check_source(path):
    path = path.resolve(strict=True)
    entries = list(path.rglob("*"))
    if any(
        entry.is_symlink() or not (entry.is_dir() or entry.is_file())
        for entry in entries
    ):
        raise ValueError("Unexpected entry in original layout package")
    digest, included = Packager.compute_content_hash(path)
    if digest != DIGEST or set(included) != {
        entry for entry in entries if entry.is_file()
    }:
        raise ValueError("Layout package differs from its public digest")


class OfflineLayout(DockerEnvironment):
    """Apply the same Docker settings to both fresh containers."""

    def __init__(self, *args, extra_docker_compose=(), **kwargs):
        super().__init__(
            *args,
            extra_docker_compose=[
                *(extra_docker_compose or ()),
                FILES / "offline.yaml",
            ],
            **kwargs,
        )

    async def start(self, force_build):
        await super().start(force_build)
        ids = subprocess.check_output(
            [
                "docker",
                "ps",
                "-q",
                "--filter",
                f"label=com.docker.compose.project={self.session_id}",
                "--filter",
                "label=com.docker.compose.service=main",
            ],
            text=True,
        ).split()
        if len(ids) != 1:
            raise RuntimeError("Expected one layout task container")
        info = json.loads(subprocess.check_output(["docker", "inspect", ids[0]]))[0]
        host = info["HostConfig"]
        image = self.task_env_config.docker_image
        digest = (image or "").rpartition("@")[2]
        role = next((name for name, pin in IMAGES.items() if pin == digest), None)
        if role is None:
            raise RuntimeError(
                "The configured layout environment has no matching image pin"
            )
        pinned_id = subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{.Id}}", image], text=True
        ).strip()
        if (
            info["Image"] != pinned_id
            or host["NetworkMode"] != "none"
            or info["Mounts"]
            or host["Privileged"]
            or not host["Init"]
        ):
            raise RuntimeError(
                "Layout image or Docker boundary differs from the pinned run"
            )
        if role == "agent":
            result = await self.exec(
                command="test ! -e /tests && test ! -e /solution && test ! -e /var/run/docker.sock"
            )
            if result.return_code:
                raise RuntimeError("Unexpected files in the original agent image")
        receipt = {
            "role": role,
            "image": info["Image"],
            "configured_digest": digest,
            "network": host["NetworkMode"],
            "init": host["Init"],
            "privileged": host["Privileged"],
            "mounts": info["Mounts"],
            "workdir": info["Config"]["WorkingDir"],
        }
        if role == "agent" and isinstance(self, TerminalLayout):
            receipt["terminal_packages"] = await self.install_terminal()
        (self.trial_paths.trial_dir / f"native-{role}.json").write_text(
            json.dumps(receipt, indent=2) + "\n"
        )


class TerminalLayout(OfflineLayout):
    async def install_terminal(self):
        """Upload only the frozen Debian archives before Terminus setup."""
        pins = json.loads((FILES / "terminal-packages.json").read_bytes())
        stage = self.trial_paths.trial_dir.parent.parent / "terminal-kit" / "stage"
        # The member names and hashes come from the reviewed, committed receipt.
        directory = "/tmp/harness-terminal-packages"
        if (await self.exec(command=f"mkdir -m 700 {directory}")).return_code:
            raise RuntimeError("Expected a fresh terminal package directory")
        for name, pin in pins.items():
            path = stage / name
            if hashlib.sha256(path.read_bytes()).hexdigest() != pin:
                raise ValueError(f"Terminal dependency differs from receipt: {name}")
            await self.upload_file(path, f"{directory}/{name}")
        result = await self.exec(
            command=f"cd {directory} && DEBIAN_FRONTEND=noninteractive apt-get -o Dir::Etc::sourcelist=/dev/null -o Dir::Etc::sourceparts=- --no-install-recommends -y install ./*.deb && tmux -V && asciinema --version && cd / && rm -r {directory}"
        )
        if result.return_code:
            raise RuntimeError(
                "Offline installation of the pinned terminal tools failed"
            )
        return pins
