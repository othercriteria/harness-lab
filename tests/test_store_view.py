import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.runtime import sandbox, store_view


class SandboxLauncherTests(unittest.TestCase):
    def test_missing_bubblewrap_refuses_launch_without_scanning_the_store(self):
        with (
            patch.object(shutil, "which", return_value=None),
            patch.object(Path, "glob", side_effect=AssertionError("unexpected scan")),
            self.assertRaisesRegex(RuntimeError, "bubblewrap unavailable"),
        ):
            sandbox.Runtime()


class StoreViewTests(unittest.TestCase):
    def setUp(self):
        self.store = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(store_view, "STORE", self.store))
        self.member = self.store / "package"
        self.member.mkdir()
        (self.member / "regular").write_bytes(b"original")
        (self.member / "link").symlink_to("regular")
        self.view = self.store / ("a" * 32 + "-harness-lab-worker-runtime-store")
        self.projection = self.view / self.member.name
        shutil.copytree(self.member, self.projection, symlinks=True)

    def select(self):
        return store_view.verified_store_view(str(self.view), [self.member])

    def test_exact_members_and_links(self):
        self.assertEqual(self.select(), self.view)
        self.assertIsNone(store_view.verified_store_view("", [self.member]))
        self.assertIsNone(
            store_view.verified_store_view(
                str(self.view), [self.member, self.store / "node"]
            )
        )
        (self.view / "unexpected").mkdir()
        self.assertIsNone(self.select())

    def test_file_bytes_even_when_metadata_matches(self):
        path = self.projection / "regular"
        path.write_bytes(b"modified")
        shutil.copystat(self.member / "regular", path)
        with self.assertRaisesRegex(ValueError, "file differs"):
            self.select()

    def test_different_permissions(self):
        (self.projection / "regular").chmod(0o700)
        with self.assertRaisesRegex(ValueError, "metadata differs"):
            self.select()

    def test_redirected_link_inside_member(self):
        link = self.projection / "link"
        link.unlink()
        link.symlink_to("../elsewhere")
        shutil.copystat(self.member / "link", link, follow_symlinks=False)
        shutil.copystat(self.member, self.projection)
        with self.assertRaisesRegex(ValueError, "symlink differs"):
            self.select()

    def test_unexpected_nested_entry(self):
        os.link(self.member / "regular", self.projection / "extra")
        shutil.copystat(self.member, self.projection)
        with self.assertRaisesRegex(ValueError, "directory differs"):
            self.select()

    def test_indirect_or_unrecognized_projection_rejected(self):
        indirect = self.store / ("b" * 32 + "-harness-lab-worker-runtime-store")
        indirect.symlink_to(self.view)
        for candidate in (indirect, self.member):
            with (
                self.subTest(candidate=candidate),
                self.assertRaisesRegex(ValueError, "immutable"),
            ):
                store_view.verified_store_view(str(candidate), [self.member])
