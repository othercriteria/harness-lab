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
SOURCES = {
    "harbor": (f"{HARBOR}/requirements.txt", "https://pypi.org/pypi/harbor/json"),
    "mini-swe-agent": ("pyproject.toml", "https://pypi.org/pypi/mini-swe-agent/json"),
    "pi": (
        f"{HARBOR}/pi/package.json",
        "https://registry.npmjs.org/@earendil-works%2Fpi-coding-agent/latest",
    ),
    "nano-llama-server": (
        "flake.nix",
        "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest",
    ),
}


def pinned(name: str, text: str) -> str:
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
        line.split("==", 1)[1] for line in lines if line.startswith(name + "==")
    ]
    return version


def latest(name: str, url: str) -> str:
    limit = 4 * 1024 * 1024
    with urllib.request.urlopen(url, timeout=10) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("release metadata exceeds 4 MiB")
    doc = json.loads(data)
    if name == "nano-llama-server":
        return doc["tag_name"]
    if name == "pi":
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
