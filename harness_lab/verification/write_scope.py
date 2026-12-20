"""Compare an authored fixture's frozen public tree to its final submission."""

from harness_lab.delegation.artifacts import file_changes
from harness_lab.tools.run_checks import snapshot

# Keep summary.json readable even if every file in the workspace changed.
PREVIEW_LIMIT = 12


def check(public, workspace, allowed):
    before = snapshot(public, ".", include_git=True)
    after = snapshot(workspace, ".", include_git=True)
    result = {"allowed_write_paths": allowed}
    if before["status"] != "captured" or after["status"] != "captured":
        return {
            **result,
            "passed": None,
            "error": "Could not safely inventory both file trees",
        }

    changes = file_changes(before["files"], after["files"])
    forbidden = sorted(changes.keys() - set(allowed))
    return {
        **result,
        "passed": not forbidden,
        "before_sha256": before["tree_sha256"],
        "after_sha256": after["tree_sha256"],
        "changed_files": len(changes),
        "violation_count": len(forbidden),
        "violations": [
            {"path": name, "operation": changes[name]}
            for name in forbidden[:PREVIEW_LIMIT]
        ],
    }
