#!/usr/bin/env python3
"""
bump_version.py - raise a plugin's version everywhere it is recorded.

Usage:
    python3 bump_version.py <plugin-dir> (major|minor|patch|X.Y.Z) [--note "text"] [--dry-run]

Updates .claude-plugin/plugin.json, the matching entry in any
.claude-plugin/marketplace.json in the plugin folder or the repository root,
and adds a dated CHANGELOG.md section. Prints every change; with --dry-run it
writes nothing. Standard library only.
"""

import datetime
import json
import os
import re
import sys


def bump(cur, part):
    if re.fullmatch(r"\d+\.\d+\.\d+", part):
        return part
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", cur or "0.0.0")
    if not m:
        sys.exit(f"current version '{cur}' is not X.Y.Z; pass an explicit version")
    ma, mi, pa = map(int, m.groups())
    if part == "major":
        return f"{ma + 1}.0.0"
    if part == "minor":
        return f"{ma}.{mi + 1}.0"
    if part == "patch":
        return f"{ma}.{mi}.{pa + 1}"
    sys.exit("part must be major, minor, patch or X.Y.Z")


def save(path, data, dry):
    if not dry:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(data)


def main():
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    dry = "--dry-run" in sys.argv
    note = None
    if "--note" in args:
        i = args.index("--note")
        note = args[i + 1]
        del args[i:i + 2]
    if len(args) != 2:
        sys.exit(__doc__)
    plugin, part = os.path.abspath(args[0]), args[1]
    mpath = os.path.join(plugin, ".claude-plugin", "plugin.json")
    manifest = json.load(open(mpath, encoding="utf-8"))
    old = manifest.get("version")
    new = bump(old, part)
    manifest["version"] = new
    save(mpath, json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", dry)
    print(f"plugin.json: {old} -> {new}")

    for base in {plugin, os.path.dirname(plugin)}:
        mk = os.path.join(base, ".claude-plugin", "marketplace.json")
        if os.path.isfile(mk):
            data = json.load(open(mk, encoding="utf-8"))
            for entry in data.get("plugins", []):
                if entry.get("name") == manifest["name"] and "version" in entry:
                    print(f"{os.path.relpath(mk, base)}: {entry['version']} -> {new}")
                    entry["version"] = new
            save(mk, json.dumps(data, indent=2, ensure_ascii=False) + "\n", dry)

    cl = os.path.join(plugin, "CHANGELOG.md")
    text = open(cl, encoding="utf-8").read() if os.path.isfile(cl) else "# Changelog\n"
    if f"## {new} " not in text:
        section = f"## {new} - {datetime.date.today()}\n\n- {note or 'TODO: describe the change.'}\n\n"
        head, _, rest = text.partition("\n## ")
        text = head.rstrip("\n") + "\n\n" + section + (("## " + rest) if rest else "")
        save(cl, text, dry)
        print(f"CHANGELOG.md: added section {new}")
    print("Dry run: nothing written." if dry else "Done. Commit, tag and push to the tracked branch.")


if __name__ == "__main__":
    main()
