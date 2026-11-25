"""Fetch the prebuilt GUI.Forms SDK at the pin and restore its published compiler cache.

SwiftEdit never builds GUI.Forms: the devkit harness (template_harness/, checked out by
.github/actions/harness-checkout or the bootstrap) resolves ci/dependencies.json's revision
to its build-<revision> release (resolve_gui_forms.py resolve --revision, the major and
platforms from devkit.toml) and unpacks that release's gui-forms-sdk-<platform>.tar.gz at
the fixed path .sdk/gui-forms-sdk, which Build-Native.py configures against.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
from typing import BinaryIO

ROOT: Path = Path(__file__).resolve().parents[1]


def run(arguments: list[str]) -> None:
    print('+ ' + ' '.join(arguments), flush=True)
    subprocess.run(arguments, check=True)


def digest(path: Path) -> str:
    with path.open('rb') as stream:
        result: str = hashlib.file_digest(stream, 'sha256').hexdigest()
    return result


def import_cache(archive: Path, destination: Path, expected: str, repository: str, revision: str,
                 platform: str) -> None:
    # Validate all metadata and paths before writing any cache/runtime entries.
    if digest(archive) != expected:
        raise ValueError('Provider cache digest differs from the dependency lock')
    with tarfile.open(archive, 'r:gz') as bundle:
        manifest_file: BinaryIO | None = bundle.extractfile('cache-manifest.json')
        if manifest_file is None:
            raise ValueError('Missing provider cache manifest')
        with manifest_file:
            manifest: dict = json.load(manifest_file)
        if (manifest.get('revision') != revision or manifest.get('platform') != platform
                or manifest.get('repository') != repository):
            raise ValueError('Provider cache source/platform mismatch')
        members: list[tarfile.TarInfo] = []
        member: tarfile.TarInfo
        for member in bundle.getmembers():
            name: str = member.name
            if not (name == '.ccache' or name.startswith('.ccache/')
                    or name == '.build/toolchain' or name.startswith('.build/toolchain/')):
                continue
            target: Path = (destination / name).resolve()
            if (not target.is_relative_to(destination.resolve()) or '\\' in name
                    or '..' in PurePosixPath(name).parts):
                raise ValueError('Unsafe provider cache path')
            if member.islnk() or not (member.isfile() or member.isdir() or member.issym()):
                raise ValueError('Unsupported provider cache entry')
            if member.issym() and ('/' in member.linkname or '\\' in member.linkname
                                   or member.linkname.startswith('.')):
                raise ValueError('Unsafe runtime link')
            members.append(member)
        bundle.extractall(destination, members=members, filter='data')


def restore_cache(platform: str, lock: dict) -> None:
    expected: str | None = lock['cache_sha256'].get(platform)
    if expected is None:
        print('No reviewed provider cache digest for ' + platform + '; building without imported objects.', flush=True)
        return
    download: Path = ROOT / '.build/cache-import' / lock['revision']
    download.mkdir(parents=True, exist_ok=True)
    archive: Path = download / ('gui-forms-cache-' + platform + '.tar.gz')
    if not archive.exists():
        result: subprocess.CompletedProcess = subprocess.run([
            'gh', 'release', 'download', 'build-' + lock['revision'], '--repo', lock['repository'],
            '--pattern', archive.name, '--dir', str(download)], check=False)
        if result.returncode:
            print('Provider cache unavailable; building without imported objects.', flush=True)
            return
    import_cache(archive, ROOT, expected, lock['repository'], lock['revision'], platform)
    print('Verified provider compiler cache imported for ' + platform, flush=True)


# The devkit harness, at the commit harness.lock pins, and the SDK's fixed path.
HARNESS: Path = ROOT / 'template_harness/harness'
SDK_PREFIX: Path = ROOT / '.sdk/gui-forms-sdk'
SDK_MODE: str = 'prebuilt-sdk'


def prepare_runtime(harness: Path, jobs: str) -> None:
    """The macOS 14 LLVM runtime: the restored one when it validates, else built by the harness's fallback."""
    runtime: Path = ROOT / '.build/toolchain/llvm-22.1.8-macos14'
    os.environ['GUI_FORMS_LLVM_RUNTIME'] = str(runtime)
    validator: list[str] = [sys.executable, str(harness / 'macos_runtime_manifest.py'), str(runtime)]
    check: subprocess.CompletedProcess = subprocess.run(validator, check=False)
    if check.returncode:
        # Only the owned generated prefix may be replaced after failed validation.
        if not runtime.resolve().is_relative_to(ROOT.resolve()):
            raise RuntimeError('Runtime prefix resolves outside the workspace')
        shutil.rmtree(runtime, ignore_errors=True)
        run([sys.executable, str(harness / 'build_macos_runtimes.py'), '--work',
             str(ROOT / '.build/llvm-runtimes'), '--prefix', str(runtime), '--jobs', jobs])
        run(validator)
    run([sys.executable, str(harness / 'audit_macos_minimum.py'), str(runtime / 'lib')])


# Local builds only: SWIFTEDIT_LOCKSTEP names the machine's lockstep record
# (D:/malkuth/cache/lockstep/current-<target>.json), the one GUI.Forms build
# every product on this machine shares. Its installed prefix carries GUI.Forms
# and the stx packages, so nothing is built here: the record is checked and
# written to sdk-lockstep/manifest.json for Build-Native.py (app-lockstep).
LOCKSTEP_VARIABLE: str = 'SWIFTEDIT_LOCKSTEP'
LOCKSTEP_MODE: str = 'lockstep-installed-prefix'


def read_lockstep(platform: str) -> dict | None:
    """The lockstep record SWIFTEDIT_LOCKSTEP names, or None when it is unset."""
    named: str = os.environ.get(LOCKSTEP_VARIABLE, '')
    if not named:
        return None
    record: dict = json.loads(Path(named).read_text(encoding='utf-8'))
    if record.get('schema') != 1 or record.get('target') != platform:
        raise ValueError('Lockstep record ' + named + ' is not a schema 1 record for ' + platform)
    return record


def prepare_lockstep(record: dict, platform: str) -> None:
    """Records the lockstep prefix in sdk-lockstep/manifest.json; builds nothing."""
    build: Path = ROOT / ('.build/native-' + platform)
    sdk: Path = build / 'sdk-lockstep'
    sdk.mkdir(parents=True, exist_ok=True)
    provider: str = 'lockstep:' + record['commit']
    manifest: dict = {'provider_revision': provider,
        'stx_rtf2md_revision': provider, 'gui_forms_prefix': record['prefix'],
        'toolchain_file': record['toolchain_file'], 'font_dir': record['font_dir'],
        'llvm_runtime': record['llvm_runtime'], 'ccache_dir': record['ccache_dir'],
        'platform': platform, 'dependency_mode': LOCKSTEP_MODE,
        'compiler': subprocess.check_output(['clang', '--version'], text=True).strip()}
    (sdk / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--platform', choices=['windows-x64', 'linux-x64', 'linux-arm64', 'macos-arm64'], required=True)
    parser.add_argument('--jobs', type=int, default=2)
    parser.add_argument('--restore-cache', action='store_true')
    parser.add_argument('--fetch-only', action='store_true')
    arguments: argparse.Namespace = parser.parse_args()
    if arguments.jobs < 1:
        parser.error('--jobs must be positive')
    os.chdir(ROOT)
    lock: dict = json.loads((ROOT / 'ci/dependencies.json').read_text())
    lockstep: dict | None = read_lockstep(arguments.platform)
    if lockstep is not None:
        if arguments.restore_cache or arguments.fetch_only:
            parser.error('a lockstep build fetches and restores nothing')
        prepare_lockstep(lockstep, arguments.platform)
        return
    if not (HARNESS / 'resolve_gui_forms.py').is_file():
        raise RuntimeError('The devkit harness is not at ' + str(HARNESS) + '; check out harness.lock\'s commit there '
                           '(.github/actions/harness-checkout, or the devkit bootstrap)')
    resolver: str = str(HARNESS / 'resolve_gui_forms.py')
    run([sys.executable, '-B', resolver, 'resolve', '--devkit', str(ROOT / 'devkit.toml'), '--workspace', str(ROOT),
         '--revision', lock['revision']])
    run([sys.executable, '-B', resolver, 'fetch', '--platform', arguments.platform, '--workspace', str(ROOT)])
    if arguments.restore_cache:
        restore_cache(arguments.platform, lock)
    if arguments.fetch_only:
        return
    if arguments.platform == 'macos-arm64':
        prepare_runtime(HARNESS, str(arguments.jobs))
    # Build-Native.py reads the prefix from here; the SDK carries the stx
    # packages (stx_rtf2md among them) beside GUI.Forms.
    sdk: Path = ROOT / ('.build/native-' + arguments.platform) / 'sdk'
    sdk.mkdir(parents=True, exist_ok=True)
    manifest: dict = {'provider_revision': lock['revision'],
        'stx_rtf2md_revision': lock['revision'], 'gui_forms_prefix': str(SDK_PREFIX),
        'platform': arguments.platform, 'dependency_mode': SDK_MODE,
        'compiler': subprocess.check_output(['clang', '--version'], text=True).strip()}
    (sdk / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')

if __name__ == '__main__':
    main()
