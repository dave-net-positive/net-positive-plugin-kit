#!/usr/bin/env python3
"""
scaffold_plugin.py - create a directory-ready Claude plugin from a spec.

Usage:
    python3 scaffold_plugin.py spec.json <output-parent-dir> [--force]

Writes <output-parent-dir>/<name>/ with .claude-plugin/plugin.json, README.md,
LICENSE (MIT) or a license field, CHANGELOG.md, .gitignore and one
skills/<skill>/SKILL.md per skill in the spec. The name is checked with the
same rules as the check skill's validator, and the run fails loudly on an
invalid spec rather than writing a broken plugin. Standard library only.
"""

import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "check", "scripts"))
import validate_plugin as vp  # noqa: E402

MIT = """MIT License

Copyright (c) {year} {holder}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

GITIGNORE = """.DS_Store
Thumbs.db
desktop.ini
__MACOSX/
__pycache__/
*.py[cod]
node_modules/
.env
.env.*
*.zip
*.skill
*.plugin
"""

SKILL_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def fail(msg):
    sys.exit(f"spec error: {msg}")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    out_parent = sys.argv[2]
    force = "--force" in sys.argv

    for key in ("name", "description", "author", "skills"):
        if not spec.get(key):
            fail(f"'{key}' is required")
    vp.check_name(spec["name"])
    bad = [f for f in vp.findings if f["severity"] in ("blocks", "stops", "warning")]
    if bad:
        fail("; ".join(f["detail"] for f in bad))
    for f in vp.findings:
        print(f"note: {f['detail']} ({f.get('title') or f['rule']})")
    author = spec["author"] if isinstance(spec["author"], dict) else {"name": spec["author"]}
    if not author.get("name"):
        fail("author.name is required")
    skills = spec["skills"]
    for s in skills:
        if not SKILL_RE.fullmatch(s.get("name", "")) or len(s["name"]) > 64:
            fail(f"skill name '{s.get('name')}' must be lowercase kebab-case, 64 characters or fewer")
        if not s.get("description") or len(s["description"]) > 1024:
            fail(f"skill '{s['name']}' needs a description of 1024 characters or fewer")

    root = os.path.join(out_parent, spec["name"])
    if os.path.exists(root) and not force:
        fail(f"{root} already exists (use --force to write into it)")
    os.makedirs(os.path.join(root, ".claude-plugin"), exist_ok=True)

    licence = spec.get("license", "MIT")
    manifest = {
        "name": spec["name"],
        "displayName": spec.get("displayName") or spec["name"].replace("-", " ").title(),
        "version": spec.get("version", "0.1.0"),
        "description": spec["description"],
        "author": author,
        "license": licence,
        "keywords": spec.get("keywords", []),
    }
    for key in ("homepage", "repository", "documentationUrl", "supportUrl", "privacyPolicyUrl",
                "termsOfServiceUrl"):
        if spec.get(key):
            manifest[key] = spec[key]
    write(root, ".claude-plugin/plugin.json", json.dumps(manifest, indent=2) + "\n")

    year = datetime.date.today().year
    if licence == "MIT":
        write(root, "LICENSE", MIT.format(year=year, holder=author["name"]))
    write(root, ".gitignore", GITIGNORE)
    write(root, "CHANGELOG.md", f"# Changelog\n\n## {manifest['version']} - {datetime.date.today()}\n\n"
                                "- Initial release.\n")

    skill_lines = "\n".join(f"- **{spec['name']}:{s['name']}**: {s['description'].split('. Use when')[0]}."
                            .replace("..", ".") for s in skills)
    readme = f"""# {manifest['displayName']}

{spec['description']}

## Skills

{skill_lines}

## What this plugin runs, sends and fetches

TODO: list every script, command, network destination and file location the
plugin uses. If it runs only local scripts and sends nothing, say so plainly.
The directory's security scan compares the plugin's behaviour with this section.

## Installation

Add the plugin's marketplace in Claude Code, or load it for one session with
`claude --plugin-dir ./{spec['name']}`.

## Licence

{licence}. See LICENSE.
"""
    write(root, "README.md", readme)

    for s in skills:
        steps = s.get("steps") or ["Step 1: TODO", "Step 2: TODO"]
        checklist = "\n".join(f"- [ ] {st}" for st in steps)
        body = f"""---
name: {s['name']}
description: {json.dumps(s['description'], ensure_ascii=False)}
---

# {s['name'].replace('-', ' ').title()}

TODO: one paragraph on what this skill does and when.

## Workflow

```
{checklist}
```
"""
        write(root, f"skills/{s['name']}/SKILL.md", body)
        if s.get("scripts"):
            os.makedirs(os.path.join(root, "skills", s["name"], "scripts"), exist_ok=True)
        if s.get("references"):
            os.makedirs(os.path.join(root, "skills", s["name"], "references"), exist_ok=True)
    print(f"Scaffolded {root}")
    print("Next: fill the TODOs, then run the check skill's validate_plugin.py on it.")


def write(root, relpath, text):
    path = os.path.join(root, relpath)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


if __name__ == "__main__":
    main()
