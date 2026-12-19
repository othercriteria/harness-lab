"""Freeze a campaign selection separately from the operator's catalog."""

import json
import re
import shutil

from harness_lab.runtime.sources import manifest, regular_source


def copy_selected(source, target, profile, protocol):
    """Capture one named protocol and server. Keep provenance outside target."""
    if not isinstance(protocol, str) or not re.fullmatch(r"[a-z0-9-]+", protocol):
        raise ValueError(f"Invalid protocol name: {protocol!r}")
    if source.is_symlink() or not source.is_dir():
        raise ValueError(f"Expected a regular source directory: {source}")
    if (
        target.exists()
        or target.is_symlink()
        or target.resolve().is_relative_to(source.resolve())
    ):
        raise ValueError(f"Expected a new target outside the catalog: {target}")

    # Hash the complete catalog once. This also rejects symlinked subdirectories.
    catalog = manifest(source)
    names = ("agent.json", "python-test-libraries.json", f"protocols/{protocol}.json")
    files = [regular_source(source / name) for name in names]
    servers = json.loads(regular_source(source / "servers.json").read_bytes())
    if not profile or not isinstance(servers, dict) or profile not in servers:
        raise ValueError(f"Missing profile selection: {profile!r}")

    target.mkdir()
    (target / "protocols").mkdir()
    for path in files:
        shutil.copyfile(path, target / path.relative_to(source))
    (target / "servers.json").write_text(
        json.dumps({profile: servers[profile]}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {
        "profile": profile,
        "protocol": protocol,
        "source_catalog_sha256": catalog["sha256"],
        "source_servers_sha256": catalog["files"]["servers.json"],
    }
