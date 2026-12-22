"""Review a few direct pins used for new work. Never install or update anything."""

import argparse
import json
import re
import tomllib
import urllib.request
from pathlib import Path

from harness_lab.operator import PROJECT

HARBOR = "examples/harbor-terminus"
PI = "@earendil-works/pi-coding-agent"
OPEN_CODE = {"opencode-v1": "o1", "opencode-v2": "o2"}
SOURCES = {
    "dspy": (f"{HARBOR}/clients/requirements.txt", "https://pypi.org/pypi/dspy/json"),
    "opencode-v1": (
        f"{HARBOR}/clients/opencode.json",
        "https://registry.npmjs.org/opencode-linux-x64/latest",
    ),
    "opencode-v2": (
        f"{HARBOR}/clients/opencode.json",
        "https://registry.npmjs.org/@opencode%2Fcli-linux-x64/latest",
    ),
    "harbor": (f"{HARBOR}/requirements.txt", "https://pypi.org/pypi/harbor/json"),
    "mini-swe-agent": ("pyproject.toml", "https://pypi.org/pypi/mini-swe-agent/json"),
    "pi": (
        f"{HARBOR}/pi/package.json",
        "https://registry.npmjs.org/@earendil-works%2Fpi-coding-agent/latest",
    ),
    "nano-llama-server": (
        "flake.nix",
        "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10",
    ),
}


def pinned(name: str, text: str) -> str:
    if name in OPEN_CODE:
        return json.loads(text)[OPEN_CODE[name]]["version"]
    if name == "pi":
        return json.loads(text)["dependencies"][PI]
    if name == "nano-llama-server":
        # Read the release from this one callPackage block, never a sibling output.
        (block,) = re.findall(
            r"(?m)^\s*packages\.nano-llama-server\s*=\s*[^;{}]+\{([^{}]*)\}", text
        )
        (version,) = re.findall(r'(?m)^\s*release\s*=\s*"([^"]+)";', block)
        return version
    lines = (
        tomllib.loads(text)["project"]["dependencies"]
        if name == "mini-swe-agent"
        else text.splitlines()
    )
    (version,) = [
        line.split("==", 1)[1].partition(" ")[0]
        for line in lines
        if line.startswith(name + "==")
    ]
    return version


def cuda_build(releases: object) -> str:
    """Compare the b-number used by Nix against recent builds of that archive."""
    if not isinstance(releases, list):
        raise ValueError("expected a GitHub releases list")
    builds = []
    for release in releases:
        if not isinstance(release, dict) or release.get("draft") is not False:
            continue
        tag = release.get("tag_name")
        if not isinstance(tag, str) or not re.fullmatch(r"b[0-9]{1,10}", tag):
            continue
        archive = f"llama-{tag}-bin-ubuntu-cuda-12.8-x64.tar.gz"
        assets = release.get("assets")
        if isinstance(assets, list) and any(
            isinstance(asset, dict)
            and asset.get("name") == archive
            and asset.get("state") == "uploaded"
            for asset in assets
        ):
            builds.append(tag)
    if not builds:
        raise ValueError("no recent llama.cpp Ubuntu CUDA 12.8 x64 archive")
    return max(builds, key=lambda tag: int(tag[1:]))


def latest(name: str, url: str) -> str:
    limit = 4 * 1024 * 1024
    with urllib.request.urlopen(url, timeout=10) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("release metadata exceeds 4 MiB")
    doc = json.loads(data)
    if name == "nano-llama-server":
        return cuda_build(doc)
    if name == "pi" or name in OPEN_CODE:
        return doc["version"]
    return doc["info"]["version"]


def version_text(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,79}", value
    ):
        raise ValueError("invalid version")
    return value


def report(root: Path, *, offline: bool) -> int:
    reviews = tomllib.loads((root / "docs/pin-review.toml").read_text())
    failed = False
    for name, (source, url) in SOURCES.items():
        try:
            current = version_text(pinned(name, (root / source).read_text()))
            review = reviews[name]
            candidate = "unchecked" if offline else version_text(latest(name, url))
            status = "offline" if offline else "review"
            if not offline:
                if current == candidate:
                    status = "same"
                elif current == review["pin"] and candidate == review["candidate"]:
                    status = "deferred"
            print(f"{name}  {current} → {candidate}  [{status}]  {source}")
            print(
                f"  {review['date']}  {review['pin']} → {review['candidate']}  {review['reason']}"
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            failed = True
            print(f"{name}  [unavailable]  {source}  {error!a}")
    return int(failed)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Only read pins and the previous decisions",
    )
    return report(PROJECT, offline=parser.parse_args().offline)


if __name__ == "__main__":
    raise SystemExit(main())
