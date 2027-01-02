"""The GUI.Forms build this workspace links: the devkit harness's resolved record.

resolve_gui_forms.py resolve writes .ci/gui_forms-resolved.json beside the SDK
its fetch unpacks at .sdk/gui-forms-sdk. devkit.toml holds only floors, so the
record is the one place a build's GUI.Forms commit is written; every package
manifest carries it, and publication refuses a release whose platforms
linked different builds (one tapeout).
"""
from __future__ import annotations

import json
from pathlib import Path
import re

RECORD: Path = Path('.ci') / 'gui_forms-resolved.json'
SDK: Path = Path('.sdk') / 'gui-forms-sdk'
FULL_COMMIT: re.Pattern[str] = re.compile(r'[0-9a-f]{40}')


def read(workspace: Path) -> dict[str, object]:
    """The resolved record, refused unless it names a full GUI.Forms commit."""
    path: Path = workspace / RECORD
    if not path.is_file():
        raise RuntimeError('no ' + RECORD.as_posix() + ' in ' + str(workspace)
                           + ': resolve GUI.Forms first (resolve_gui_forms.py resolve)')
    record: object = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(record, dict):
        raise RuntimeError(str(path) + ' is not a resolved record')
    revision: object = record.get('revision')
    if not isinstance(revision, str) or FULL_COMMIT.fullmatch(revision) is None:
        raise RuntimeError(str(path) + ' names no full GUI.Forms commit (revision)')
    return record


def sdk_record(workspace: Path, platform: str) -> dict[str, object]:
    """What a package manifest records of the SDK it linked: the resolved
    commit, its version and the platform."""
    record: dict[str, object] = read(workspace)
    result: dict[str, object] = {'provider_revision': record['revision'], 'platform': platform}
    version: object = record.get('version')
    if isinstance(version, str):
        result['version'] = version
    return result


def one_tapeout(revisions: dict[str, str]) -> str:
    """The one GUI.Forms commit every platform's package linked; refused when a
    platform names none, a short or malformed one, or another platform's
    differs."""
    distinct: set[str] = set()
    platform: str
    revision: str
    for platform, revision in revisions.items():
        if not isinstance(revision, str) or FULL_COMMIT.fullmatch(revision) is None:
            raise RuntimeError('Unexpected dependencies in release: ' + platform + ' records no full GUI.Forms commit')
        distinct.add(revision)
    if len(distinct) != 1:
        raise RuntimeError('Mixed GUI.Forms builds in release: ' + ', '.join(
            platform + ' ' + revision[:12] for platform, revision in sorted(revisions.items())))
    result: str = distinct.pop()
    return result
