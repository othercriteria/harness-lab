import json
import tempfile
import unittest
from pathlib import Path

from harness_lab.runtime import sources
from harness_lab.runtime.config_capture import copy_selected

AGENT = b'{  "agent": "a", "x": [1, 2] }\n'  # non-canonical: proves byte copy
LIBS = b'{"libraries": {"pytest": ">=8"}}\n'
ALPHA = b'{"protocol": "alpha", "v": 1}\n'
BETA = b'{"protocol": "beta", "v": 2}\n'
SERVERS = {
    "prod": {"url": "https://prod.example", "port": 443},
    "dev": {"url": "http://dev.example", "port": 8080},
    "mvp": {"url": "https://mvp.example"},
}


def make_source(root):
    (root / "protocols").mkdir(parents=True)
    (root / "agent.json").write_bytes(AGENT)
    (root / "python-test-libraries.json").write_bytes(LIBS)
    (root / "protocols" / "alpha.json").write_bytes(ALPHA)
    (root / "protocols" / "beta.json").write_bytes(BETA)
    (root / "servers.json").write_text(json.dumps(SERVERS), encoding="utf-8")
    return root


def snapshot(root):
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(Path(root).rglob("*"))
        if p.is_file()
    }


class CopySelectedTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = make_source(self.base / "source")
        self.target = self.base / "target"

    def capture(self, profile="prod", protocol="alpha", target=None):
        return copy_selected(self.source, target or self.target, profile, protocol)

    def test_copies_exactly_and_filters_servers(self):
        provenance = self.capture()
        self.assertEqual(
            set(snapshot(self.target)),
            {
                "agent.json",
                "python-test-libraries.json",
                "protocols/alpha.json",
                "servers.json",
            },
        )
        self.assertEqual((self.target / "agent.json").read_bytes(), AGENT)
        self.assertEqual(
            (self.target / "python-test-libraries.json").read_bytes(), LIBS
        )
        self.assertEqual((self.target / "protocols" / "alpha.json").read_bytes(), ALPHA)
        servers = json.loads((self.target / "servers.json").read_text())
        self.assertEqual(servers, {"prod": SERVERS["prod"]})
        self.assertEqual(
            provenance,
            {
                "profile": "prod",
                "protocol": "alpha",
                "source_catalog_sha256": sources.manifest(self.source)["sha256"],
                "source_servers_sha256": sources.manifest(self.source)["files"][
                    "servers.json"
                ],
            },
        )

    def test_servers_json_is_deterministic(self):
        self.capture()
        first = (self.target / "servers.json").read_bytes()
        servers = {**SERVERS, "prod": dict(reversed(SERVERS["prod"].items()))}
        (self.source / "servers.json").write_text(json.dumps(servers))
        self.capture(target=self.base / "target2")
        self.assertEqual(first, (self.base / "target2" / "servers.json").read_bytes())

    def test_protocol_selection(self):
        self.capture(protocol="beta")
        self.assertEqual((self.target / "protocols" / "beta.json").read_bytes(), BETA)
        self.assertFalse((self.target / "protocols" / "alpha.json").exists())

    # Mutation controls: unrelated changes affect provenance only;
    # selected changes affect both target and provenance.
    def test_unrelated_servers_row_affects_provenance_not_target(self):
        before = self.capture()
        before_target = snapshot(self.target)
        servers = json.loads((self.source / "servers.json").read_text())
        servers["dev"]["port"] = 9999
        (self.source / "servers.json").write_text(json.dumps(servers), encoding="utf-8")
        after = self.capture(target=self.base / "target2")
        self.assertNotEqual(
            after["source_catalog_sha256"], before["source_catalog_sha256"]
        )
        self.assertEqual(snapshot(self.base / "target2"), before_target)

    def test_selected_servers_row_affects_target_and_provenance(self):
        before = self.capture()
        before_target = snapshot(self.target)
        servers = json.loads((self.source / "servers.json").read_text())
        servers["prod"]["port"] = 8443
        (self.source / "servers.json").write_text(json.dumps(servers), encoding="utf-8")
        after = self.capture(target=self.base / "target2")
        self.assertNotEqual(
            after["source_catalog_sha256"], before["source_catalog_sha256"]
        )
        after_target = snapshot(self.base / "target2")
        self.assertNotEqual(after_target, before_target)
        self.assertEqual(
            json.loads(after_target["servers.json"]),
            {"prod": {**SERVERS["prod"], "port": 8443}},
        )

    def test_unrelated_protocol_affects_provenance_not_target(self):
        before = self.capture(protocol="alpha")
        before_target = snapshot(self.target)
        (self.source / "protocols" / "beta.json").write_bytes(
            b'{"protocol": "beta", "v": 99}\n'
        )
        after = self.capture(protocol="alpha", target=self.base / "target2")
        self.assertNotEqual(
            after["source_catalog_sha256"], before["source_catalog_sha256"]
        )
        self.assertEqual(snapshot(self.base / "target2"), before_target)

    def test_selected_protocol_affects_target_and_provenance(self):
        before = self.capture(protocol="alpha")
        before_target = snapshot(self.target)
        (self.source / "protocols" / "alpha.json").write_bytes(
            b'{"protocol": "alpha", "v": 42}\n'
        )
        after = self.capture(protocol="alpha", target=self.base / "target2")
        self.assertNotEqual(
            after["source_catalog_sha256"], before["source_catalog_sha256"]
        )
        after_target = snapshot(self.base / "target2")
        self.assertEqual(
            after_target["protocols/alpha.json"], b'{"protocol": "alpha", "v": 42}\n'
        )
        for key, value in before_target.items():
            if key != "protocols/alpha.json":
                self.assertEqual(after_target[key], value)

    def test_missing_selection_rejected(self):
        for profile, protocol in [
            ("nope", "alpha"),
            ("prod", "gamma"),
            ("", "alpha"),
            ("prod", ""),
        ]:
            with self.subTest(profile=profile, protocol=protocol):
                with self.assertRaises(ValueError):
                    self.capture(profile=profile, protocol=protocol)
                self.assertFalse(self.target.exists())

    def test_missing_file_rejected(self):
        (self.source / "agent.json").unlink()
        with self.assertRaises(ValueError):
            self.capture()
        self.assertFalse(self.target.exists())

    def test_invalid_protocol_names_rejected(self):
        for bad in [
            "Alpha",
            "alpha\n",
            "a/b",
            "../alpha",
            "a_b",
            "a b",
            "a.json",
            "é",
            None,
        ]:
            with self.subTest(protocol=bad):
                with self.assertRaises(ValueError):
                    self.capture(protocol=bad)
                self.assertFalse(self.target.exists())

    def test_existing_target_not_overwritten(self):
        self.target.mkdir()
        (self.target / "keep.txt").write_text("keep", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.capture()
        self.assertEqual((self.target / "keep.txt").read_text(), "keep")

    def test_symlink_rejected(self):
        link = self.base / "link.json"
        link.write_bytes(AGENT)
        (self.source / "agent.json").unlink()
        (self.source / "agent.json").symlink_to(link)
        with self.assertRaises(ValueError):
            self.capture()
        self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
