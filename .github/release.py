"""The release notes for a tag, after checking the tag is releasable: `python3 .github/release.py v0.7.1`.

The release workflow (.github/workflows/release.yml) runs it on every pushed `v*` tag and makes a draft
release from what it prints. It refuses (exit 1, the reason on stderr) unless the tag names the version
every versioned file carries (CLAUDE.md "Releasing": plugin.json, __init__.py, the README pin lines)
and the CHANGELOG has a dated section for it, so a tag pushed before the release commit drafts nothing.
Standard library only, like the plugin.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = "plugins/discipline"


class NotReleasable(Exception):
    pass


def versions(root: Path) -> dict[str, str]:
    """The version each versioned file carries, by file."""
    found = {}
    manifest = root / PLUGIN / ".claude-plugin/plugin.json"
    found[str(manifest.relative_to(root))] = json.loads(manifest.read_text())["version"]
    init = root / PLUGIN / "src/discipline/__init__.py"
    m = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', init.read_text(), re.MULTILINE)
    found[str(init.relative_to(root))] = m.group(1) if m else "(none)"
    for readme in (root / "README.md", root / PLUGIN / "README.md"):
        pins = sorted(set(re.findall(r"chaordic-io/discipline@v([^#\"'\s]+)", readme.read_text())))
        found[str(readme.relative_to(root))] = ", ".join(pins) or "(no uvx pin)"
    return found


def notes(tag: str, root: Path = ROOT) -> str:
    """The CHANGELOG section for `tag`'s version, without its heading; NotReleasable when it isn't."""
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise NotReleasable(f"{tag}: a release tag is v<major>.<minor>.<patch>")
    version = tag[1:]
    wrong = {f: v for f, v in versions(root).items() if v != version}
    if wrong:
        raise NotReleasable(f"{tag}: these files carry another version: "
                            + "; ".join(f"{f} has {v}" for f, v in wrong.items()))
    changelog = (root / "CHANGELOG.md").read_text()
    headings = re.findall(rf"^## {re.escape(version)}\b.*$", changelog, re.MULTILINE)
    if len(headings) != 1:
        raise NotReleasable(f"{tag}: CHANGELOG.md needs exactly one '## {version} (YYYY-MM-DD)' section, "
                            f"found {len(headings)}")
    if not re.fullmatch(rf"## {re.escape(version)} \(\d{{4}}-\d{{2}}-\d{{2}}\)", headings[0]):
        raise NotReleasable(f"{tag}: the CHANGELOG heading is '{headings[0]}', not dated "
                            f"'## {version} (YYYY-MM-DD)'")
    start = changelog.index(headings[0]) + len(headings[0])
    end = changelog.find("\n## ", start)
    body = changelog[start:end if end != -1 else len(changelog)].strip()
    if not body:
        raise NotReleasable(f"{tag}: the CHANGELOG section for {version} is empty")
    return body + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python3 .github/release.py <tag>", file=sys.stderr)
        return 2
    try:
        sys.stdout.write(notes(argv[0]))
    except NotReleasable as e:
        print(f"not releasable: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
