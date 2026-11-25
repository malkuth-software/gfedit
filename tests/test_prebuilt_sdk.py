import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import prepare_dependencies


class PrebuiltSdkTests(unittest.TestCase):
    """prepare_dependencies.py fetches the prebuilt SDK at the pin; it never clones or builds GUI.Forms."""

    def setUp(self) -> None:
        # main() changes into the workspace root.
        self.addCleanup(os.chdir, os.getcwd())

    def prepare(self, root: Path, platform: str, extra: list[str]) -> list[list[str]]:
        (root / 'ci').mkdir()
        (root / 'ci/dependencies.json').write_text(json.dumps(
            {'repository': 'malkuth-software/gui_forms', 'revision': 'a' * 40, 'cache_sha256': {}}))
        harness: Path = root / 'template_harness/harness'
        harness.mkdir(parents=True)
        (harness / 'resolve_gui_forms.py').write_text('')
        commands: list[list[str]] = []
        with mock.patch.object(prepare_dependencies, 'ROOT', root), \
                mock.patch.object(prepare_dependencies, 'HARNESS', harness), \
                mock.patch.object(prepare_dependencies, 'SDK_PREFIX', root / '.sdk/gui-forms-sdk'), \
                mock.patch.object(prepare_dependencies, 'run', commands.append), \
                mock.patch.object(prepare_dependencies.subprocess, 'check_output', return_value='clang 22.1.8'), \
                mock.patch.object(sys, 'argv', ['prepare_dependencies.py', '--platform', platform] + extra):
            prepare_dependencies.main()
        return commands

    def test_resolves_the_pinned_revision_and_fetches_its_sdk(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root: Path = Path(directory)
            commands: list[list[str]] = self.prepare(root, 'linux-x64', [])
            self.assertEqual(commands[0][3:], ['resolve', '--devkit', str(root / 'devkit.toml'),
                                               '--workspace', str(root), '--revision', 'a' * 40])
            self.assertEqual(commands[1][3:], ['fetch', '--platform', 'linux-x64', '--workspace', str(root)])
            self.assertEqual(len(commands), 2)
            self.assertFalse(any('build_sdk.py' in part or 'clone' in part for command in commands for part in command))
            manifest: dict = json.loads((root / '.build/native-linux-x64/sdk/manifest.json').read_text())
            self.assertEqual(manifest['dependency_mode'], 'prebuilt-sdk')
            self.assertEqual(manifest['gui_forms_prefix'], str(root / '.sdk/gui-forms-sdk'))
            self.assertEqual(manifest['provider_revision'], 'a' * 40)

    def test_fetch_only_writes_no_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root: Path = Path(directory)
            self.prepare(root, 'windows-x64', ['--fetch-only'])
            self.assertFalse((root / '.build').exists())

    def test_missing_harness_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root: Path = Path(directory)
            with mock.patch.object(prepare_dependencies, 'HARNESS', root / 'absent'), \
                    mock.patch.object(prepare_dependencies, 'ROOT', root), \
                    mock.patch.object(sys, 'argv', ['prepare_dependencies.py', '--platform', 'linux-x64']):
                (root / 'ci').mkdir()
                (root / 'ci/dependencies.json').write_text(json.dumps({'revision': 'a' * 40, 'cache_sha256': {}}))
                with self.assertRaises(RuntimeError):
                    prepare_dependencies.main()


if __name__ == '__main__':
    unittest.main()
