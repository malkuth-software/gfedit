"""The class: a package or a release records a GUI.Forms build other than the
one it linked (tools/resolved_record.py). devkit.toml holds only floors, so
the resolved record is the one place the linked commit is written: a package
without it, with a short or malformed commit, or a release whose platforms
linked different builds, is refused. Controls: a well-formed record and one
commit across every platform are accepted, so the refusals are not a check
that refuses everything."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import resolved_record  # noqa: E402

COMMIT: str = '1604fb1e5f078c7691e7d2d4674eb4c84ae8a90a'
OTHER: str = 'df09d23b1d6bc2e538f45cc3e7eb5d349da813e3'


def workspace_with(record: object | None) -> Path:
    root: Path = Path(tempfile.mkdtemp(prefix='resolved-record-'))
    if record is not None:
        path: Path = root / resolved_record.RECORD
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(record), encoding='utf-8')
    return root


class PackageRecordTests(unittest.TestCase):
    def test_a_full_commit_is_recorded(self) -> None:
        # Control.
        recorded: dict[str, object] = resolved_record.sdk_record(
            workspace_with({'revision': COMMIT, 'version': '1.0.6'}), 'linux-x64')
        self.assertEqual(recorded, {'provider_revision': COMMIT, 'platform': 'linux-x64', 'version': '1.0.6'})

    def test_no_record_is_refused(self) -> None:
        with self.assertRaisesRegex(RuntimeError, 'resolve GUI.Forms first'):
            resolved_record.read(workspace_with(None))

    def test_a_short_or_malformed_commit_is_refused(self) -> None:
        for revision in [COMMIT[:12], COMMIT.upper(), COMMIT + '0', '', None, 7, 'main']:
            with self.subTest(revision=revision):
                with self.assertRaisesRegex(RuntimeError, 'no full GUI.Forms commit'):
                    resolved_record.read(workspace_with({'revision': revision}))

    def test_a_record_that_is_not_an_object_is_refused(self) -> None:
        for record in [[COMMIT], COMMIT, 1]:
            with self.subTest(record=record):
                with self.assertRaises(RuntimeError):
                    resolved_record.read(workspace_with(record))


class OneTapeoutTests(unittest.TestCase):
    def test_one_commit_everywhere_is_accepted(self) -> None:
        # Control.
        platforms: dict[str, str] = {name: COMMIT for name in ['windows-x64', 'macos-arm64', 'linux-x64']}
        self.assertEqual(resolved_record.one_tapeout(platforms), COMMIT)

    def test_mixed_builds_are_refused(self) -> None:
        with self.assertRaisesRegex(RuntimeError, 'Mixed GUI.Forms builds'):
            resolved_record.one_tapeout({'windows-x64': COMMIT, 'macos-arm64': OTHER, 'linux-x64': COMMIT})

    def test_a_platform_without_a_full_commit_is_refused(self) -> None:
        for revision in ['', COMMIT[:12], 'main']:
            with self.subTest(revision=revision):
                with self.assertRaisesRegex(RuntimeError, 'records no full GUI.Forms commit'):
                    resolved_record.one_tapeout({'windows-x64': COMMIT, 'linux-x64': revision})


if __name__ == '__main__':
    unittest.main()
