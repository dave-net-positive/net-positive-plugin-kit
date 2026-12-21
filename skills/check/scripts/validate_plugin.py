#!/usr/bin/env python3
"""
validate_plugin.py - deterministic pre-submission check for a Claude plugin
against Anthropic's plugin directory checklist.

Usage:
    python3 validate_plugin.py <plugin-dir> [--repo-root DIR] [--json OUT] [--strict]

<plugin-dir> is the folder that holds .claude-plugin/plugin.json. The repository
root is found with git when available; pass --repo-root to override.

Each finding carries the directory's own result: stops (validation stops),
blocks, hold (held for a reviewer), warning or note. Exit code is 2 when any
finding stops or blocks, 1 with --strict when any is held, otherwise 0.

Rules and thresholds live in rules.json beside this script, so a change to
Anthropic's checklist is a data edit, not a code edit. Standard library only.
"""

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = json.load(open(os.path.join(HERE, "rules.json"), encoding="utf-8"))
L = RULES["limits"]

SEVERITY_ORDER = ["stops", "blocks", "hold", "warning", "note"]
LABEL = {"stops": "VALIDATION STOPS", "blocks": "BLOCKS", "hold": "POLICY HOLD",
         "warning": "WARNING", "note": "NOTE"}

SCRIPT_EXTS = {".sh", ".bash", ".zsh", ".py", ".js", ".mjs", ".cjs", ".ts", ".ps1", ".bat", ".cmd", ".rb", ".pl"}
SHELL_EXTS = {".sh", ".bash"}
KNOWN_BINARY_EXTS = {".zip", ".pdf", ".ico", ".exe", ".dll", ".so", ".dylib", ".jar", ".whl", ".skill",
                     ".mcpb", ".dxt", ".tar", ".gz", ".tgz", ".7z", ".rar", ".bin", ".pyc", ".class", ".wasm",
                     ".docx", ".xlsx", ".pptx", ".mp3", ".mp4", ".mov", ".bmp", ".tiff"}
IMAGE_MAGIC = {".png": [b"\x89PNG\r\n\x1a\n"], ".jpg": [b"\xff\xd8\xff"], ".jpeg": [b"\xff\xd8\xff"],
               ".gif": [b"GIF87a", b"GIF89a"], ".webp": [b"RIFF"]}
IMAGE_END = {".png": b"IEND\xaeB`\x82", ".jpg": b"\xff\xd9", ".jpeg": b"\xff\xd9", ".gif": b";"}
COMPONENT_DIRS = ["skills", "commands", "agents", "hooks", "output-styles", "workflows", "themes", "monitors"]
INSTALL_RE = re.compile(r"\b(npm\s+(install|i|ci)\b|pip3?\s+install|uv\s+pip\s+install|uv\s+sync|bun\s+install|"
                        r"pnpm\s+(install|add)|yarn\s+(install|add)|poetry\s+install|gem\s+install|cargo\s+install)")
LAUNCH_RE = re.compile(r"(?<![\w-])(npx|bunx|pnpm\s+dlx|yarn\s+dlx|uvx|pipx\s+run|uv\s+run)(?![\w-])([^\n;&|]*)")
SEMVER = r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?"
URL_RE = re.compile(r"\b(?:https?|wss?)://([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
PLACEHOLDER_HOSTS = {"example.com", "example.org", "example.net", "localhost"}

findings = []


def add(sev, rule, detail, file=None, title=None, fix=None):
    findings.append({"severity": sev, "rule": rule, "title": title, "file": file, "detail": detail, "fix": fix})


def rel(path, base):
    return os.path.relpath(path, base).replace(os.sep, "/")


def read_text(path, limit=None):
    try:
        with open(path, "rb") as fh:
            data = fh.read(limit) if limit else fh.read()
    except OSError:
        return None
    if b"\x00" in data[:8192]:
        return None
    return data.decode("utf-8", errors="replace")


def load_json(path, plugin, rule, title):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        add("blocks", rule, f"Not valid JSON: {exc}", rel(path, plugin), title, "Fix the JSON syntax.")
        return None


# ---------------------------------------------------------------- repository

def find_repo_root(plugin, override):
    if override:
        return os.path.abspath(override)
    try:
        out = subprocess.run(["git", "-C", plugin, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return os.path.abspath(out.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return plugin


TRACKED = None  # set of absolute paths git would push, or None outside git


def load_tracked(repo):
    """Files git would commit (tracked plus untracked, not ignored), so ignored
    build output such as __pycache__ is not reported."""
    global TRACKED
    try:
        out = subprocess.run(["git", "-C", repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return
    if out.returncode != 0:
        return
    files = {os.path.normpath(os.path.join(repo, f)) for f in out.stdout.decode("utf-8", "replace").split("\0") if f}
    dirs = set()
    for f in files:
        d = os.path.dirname(f)
        while len(d) > len(repo) and d not in dirs:
            dirs.add(d)
            d = os.path.dirname(d)
    TRACKED = files | dirs


def walk(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != ".git"
                   and (TRACKED is None or os.path.join(d, x) in TRACKED)]
        files = [x for x in files if TRACKED is None or os.path.join(d, x) in TRACKED]
        for name in dirs + files:
            yield os.path.join(d, name), name, name in dirs


def check_repository(repo, plugin):
    in_plugin = lambda p: os.path.commonpath([p, plugin]) == plugin
    entries, total = 0, 0
    lower_seen = {}
    for path, name, is_dir in walk(repo):
        entries += 1
        r = rel(path, repo)
        if os.path.islink(path):
            sev = "blocks" if in_plugin(path) else "warning"
            add(sev, "No symbolic links", f"Symbolic link: {r}", r, fix="Commit the real file or folder instead.")
            continue
        low = name.lower()
        if name in RULES["os_junk"] and in_plugin(path):
            add("blocks", "No OS system files", f"System file in plugin folder: {r}", r,
                "Files in the repository the scanner won't accept", f"Delete it and add {name} to .gitignore.")
        if ":" in name or name.endswith((".", " ")) or low.split(".")[0] in RULES["windows_device_names"]:
            add("stops", "Portable file names", f"Name invalid on Windows or macOS: {r}", r,
                "Couldn't validate that repository", "Rename it.")
        key = (os.path.dirname(path), low)
        if key in lower_seen and lower_seen[key] != name:
            add("stops", "Portable file names", f"Names differ only by case: {lower_seen[key]} / {name}", r,
                "Couldn't validate that repository", "Rename one of them.")
        lower_seen[key] = name
        if not is_dir:
            size = os.path.getsize(path)
            total += size
            if size > L["file_stop_bytes"] and in_plugin(path):
                add("stops", "Repository size", f"File over 5 MiB: {r} ({size} bytes)", r,
                    "Repository too large to validate", "Remove it or move it out of the plugin folder.")
            if name == ".gitattributes":
                txt = read_text(path) or ""
                for bad in ("export-ignore", "export-subst", "filter="):
                    if bad in txt:
                        add("stops", ".gitattributes", f"{r} uses {bad}", r, "Couldn't validate that repository",
                            "Remove that attribute.")
            if in_plugin(path) and size < 200:
                head = read_text(path, 200) or ""
                if head.startswith("version https://git-lfs"):
                    add("blocks", "No Git LFS pointers", f"Git LFS pointer file: {r}", r,
                        fix="Commit the real file, not via LFS.")
    if entries >= L["repo_max_entries"]:
        add("stops", "Repository size", f"{entries} files and folders (limit {L['repo_max_entries']})", None,
            "Repository too large to validate")
    if total > L["repo_max_unpacked_bytes"]:
        add("stops", "Repository size", f"{total} bytes unpacked (limit 256 MiB)", None,
            "Repository too large to validate")
    gm = os.path.join(repo, ".gitmodules")
    if os.path.exists(gm):
        add("warning", "No Git submodules", "Repository has .gitmodules; any submodule the plugin loads blocks.",
            ".gitmodules", fix="Vendor the files instead of using a submodule.")
    if plugin != repo:
        for part in rel(plugin, repo).split("/"):
            if not re.fullmatch(r"[A-Za-z0-9._-]+", part):
                add("stops", "Plugin path", f"Folder name '{part}' on the plugin path uses other characters", None,
                    "Couldn't validate that repository", "Use letters, digits, dots, hyphens and underscores.")


# ---------------------------------------------------------------- manifest

def scripts_of(s):
    out = set()
    for ch in s:
        if ch.isalpha():
            n = unicodedata.name(ch, "")
            out.add(n.split(" ")[0] if n else "UNKNOWN")
    return out


def check_identity_text(value, field):
    if not isinstance(value, str):
        return
    if any(unicodedata.category(c) == "Cf" for c in value):
        add("blocks", "One writing system", f"{field} contains invisible characters", ".claude-plugin/plugin.json",
            fix="Remove zero-width or formatting characters.")
    sc = scripts_of(value)
    if len(sc) > 1:
        add("blocks", "One writing system", f"{field} mixes writing systems: {', '.join(sorted(sc))}",
            ".claude-plugin/plugin.json", fix="Use one script; replace look-alike letters.")


def check_name(name):
    mf = ".claude-plugin/plugin.json"
    if not isinstance(name, str) or not name:
        add("blocks", "Manifest name", "name is missing", mf, fix="Set a kebab-case name.")
        return
    if any(ord(c) > 127 for c in name):
        add("blocks", "Manifest name", f"name '{name}' has non-ASCII characters", mf, "Non-ASCII identifier")
    elif not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?", name):
        add("warning", "Manifest name", f"name '{name}' breaks the pattern: lowercase letters, digits, hyphens, "
            "max 64, starting and ending with a letter or digit", mf)
    norm = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    words = norm.split("-")
    if norm in RULES["reserved_whole_names"]:
        add("blocks", "Distinctive name", f"name '{name}' is a reserved word", mf, "Name is taken",
            "Build the name around your own product or project name.")
    elif any(norm.startswith(p) for p in RULES["reserved_prefixes"]):
        add("blocks", "Distinctive name", f"name '{name}' starts with a prefix reserved for Anthropic", mf,
            "Name is taken")
    elif ("official" in words and any(b in words for b in RULES["brand_words"])):
        add("blocks", "Distinctive name", f"name '{name}' presents itself as official", mf, "Name is taken")
    elif any(b in words for b in RULES["brand_words"]):
        add("hold", "Distinctive name", f"name '{name}' uses an Anthropic brand word", mf,
            "Name matches a known brand")
    elif all(w in RULES["generic_words"] for w in words):
        add("hold", "Distinctive name", f"name '{name}' is made only of generic words", mf,
            "Name may be confused with an existing listing", "Add a distinctive product or project word.")


def check_manifest(plugin, manifest):
    mf = ".claude-plugin/plugin.json"
    check_name(manifest.get("name"))
    check_identity_text(manifest.get("displayName"), "displayName")
    author = manifest.get("author")
    if isinstance(author, dict):
        check_identity_text(author.get("name"), "author.name")
    for key in ("description", "author", "version"):
        if not manifest.get(key):
            add("warning", "Manifest metadata", f"'{key}' is not set", mf, fix=f"Set {key} in plugin.json.")
    known = RULES["manifest_keys"]
    for key in manifest:
        if key in known:
            continue
        close = difflib.get_close_matches(key, RULES["component_keys"], n=1, cutoff=0.75)
        if close or key.lower() in [k.lower() for k in RULES["component_keys"]]:
            add("blocks", "Component key spelling", f"'{key}' looks like a misspelt '{(close or [key])[0]}'", mf,
                fix="Use the exact spelling from the manifest reference.")
        elif key in ("themes", "monitors"):
            add("warning", "Manifest keys", f"top-level '{key}' should move into 'experimental'", mf)
        else:
            add("warning", "Manifest keys", f"unrecognised top-level key '{key}' is stripped at load", mf)
    exp = manifest.get("experimental")
    if isinstance(exp, dict):
        for key in exp:
            if key in RULES["component_keys"]:
                add("blocks", "Component key spelling", f"'{key}' is inside 'experimental'; move it to the top level",
                    mf)
            elif key not in RULES["experimental_keys"]:
                add("warning", "Manifest keys", f"unrecognised key experimental.{key}", mf)
    uc = manifest.get("userConfig")
    if isinstance(uc, dict):
        for k, v in uc.items():
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k):
                add("blocks", "userConfig", f"userConfig key '{k}' is not an identifier", mf)
            if not isinstance(v, dict):
                continue
            for f in v:
                if f not in RULES["userconfig_fields"]:
                    add("blocks", "userConfig", f"userConfig.{k} has unknown field '{f}' (strict object)", mf)
            for f in ("type", "title", "description"):
                if f not in v:
                    add("blocks", "userConfig", f"userConfig.{k} is missing required '{f}'", mf)
            if v.get("type") and v["type"] not in RULES["userconfig_types"]:
                add("blocks", "userConfig", f"userConfig.{k} type '{v['type']}' is not valid", mf)
    for key in ("homepage", "documentationUrl", "supportUrl", "privacyPolicyUrl", "termsOfServiceUrl"):
        val = manifest.get(key)
        if val and key != "homepage" and not str(val).startswith("https://"):
            add("warning", "Listing fields", f"{key} should be an https:// URL", mf)
    icon = manifest.get("icon")
    if icon and not os.path.isfile(os.path.join(plugin, icon)):
        add("warning", "Listing fields", f"icon '{icon}' not found in the plugin", mf)


def check_component_paths(plugin, manifest):
    mf = ".claude-plugin/plugin.json"

    def one(key, p):
        if not isinstance(p, str):
            return
        if key == "mcpServers" and p.startswith("https://"):
            if p.endswith((".mcpb", ".dxt")):
                add("blocks", "MCP bundles", f"MCP bundle fetched from a URL: {p}", mf,
                    fix="Declare the server with command and args, or url.")
            return
        if key == "skills" and p in (".", "./"):
            return
        if not p.startswith("./"):
            add("blocks", "Component paths", f"{key} path '{p}' must start with ./", mf)
        if ".." in p.split("/") or os.path.isabs(p):
            add("blocks", "Component paths", f"{key} path '{p}' points outside the plugin folder", mf)
            return
        full = os.path.normpath(os.path.join(plugin, p))
        if os.path.commonpath([full, plugin]) != plugin:
            add("blocks", "Component paths", f"{key} path '{p}' resolves outside the plugin folder", mf)
        elif not os.path.exists(full):
            add("blocks", "Component paths", f"{key} path '{p}' not found", mf)
        if key == "mcpServers" and p.endswith((".mcpb", ".dxt")):
            add("hold", "MCP bundles", f"Bundled MCP server {p}", mf, "Bundled MCP server not inspected",
                "Declare the server with command and args, or url.")
        if key == "hooks" and os.path.normpath(p) == os.path.normpath("./hooks/hooks.json"):
            add("warning", "Hooks", "plugin.json 'hooks' names hooks/hooks.json, which loads automatically", mf,
                fix="Remove it from plugin.json.")

    for key in RULES["component_keys"] + ["types"]:
        val = manifest.get(key)
        if val is None:
            continue
        items = val if isinstance(val, list) else [val]
        for item in items:
            if isinstance(item, str):
                one(key, item)
            elif key == "commands" and isinstance(item, dict):
                for cname, spec in item.items():
                    if isinstance(spec, dict):
                        if ("source" in spec) == ("content" in spec):
                            add("blocks", "Component paths", f"command '{cname}' needs exactly one of source/content",
                                mf)
                        one("commands", spec.get("source"))
    exp = manifest.get("experimental") or {}
    for key in ("themes", "monitors"):
        v = exp.get(key) if isinstance(exp, dict) else None
        for item in (v if isinstance(v, list) else [v]):
            if isinstance(item, str):
                one(key, item)


# ---------------------------------------------------------------- docs and files

def count_readme_words(text):
    text = re.sub(r"(?ms)^\s*(```|~~~).*?^\s*\1", " ", text)
    return len(re.findall(r"[A-Za-z0-9][\w'’-]*", text))


def check_docs(plugin, manifest):
    readmes = [f for f in os.listdir(plugin) if f.lower().startswith("readme")]
    if not readmes:
        add("blocks", "README", "No README in the plugin folder", None, "README missing",
            "Add README.md describing what the plugin does, runs, sends and fetches.")
        readme_text = ""
    else:
        readme = "README.md" if "README.md" in readmes else readmes[0]
        readme_text = read_text(os.path.join(plugin, readme)) or ""
        words = count_readme_words(readme_text)
        if words < L["readme_min_words"]:
            add("blocks", "README", f"{readme} has {words} words outside code blocks (minimum 40)", readme,
                "README too short")
    has_license = any(f.upper().startswith(("LICENSE", "LICENCE")) for f in os.listdir(plugin))
    if not has_license and not manifest.get("license"):
        add("blocks", "Licence", "No LICENSE file and no 'license' in plugin.json", None, "License missing",
            "Add a LICENSE file or set license to an SPDX identifier.")
    if os.path.exists(os.path.join(plugin, "CLAUDE.md")):
        add("warning", "Layout", "CLAUDE.md at the plugin root is not loaded as context", "CLAUDE.md",
            fix="Move the instructions into a skill.")
    if os.path.isdir(os.path.join(plugin, "bin")):
        add("warning", "Layout", "bin/ stops claude.ai and Cowork installing the plugin", "bin/",
            fix="Move executables to scripts/ unless the plugin is for Claude Code only.")
    return readme_text


def plugin_files(plugin):
    out = []
    for path, name, is_dir in walk(plugin):
        if not is_dir and not os.path.islink(path):
            out.append(path)
    return out


def check_files(plugin, files, readme_text):
    if len(files) > L["plugin_max_files"]:
        add("hold", "File count", f"{len(files)} files (limit {L['plugin_max_files']})", None,
            "Files or downloads the validator couldn't inspect")
    imgs, fonts = set(RULES["image_exts"]), set(RULES["font_exts"])
    images = []
    for path in files:
        r = rel(path, plugin)
        ext = os.path.splitext(path)[1].lower()
        size = os.path.getsize(path)
        if ext in imgs:
            images.append(r)
            if ext in IMAGE_MAGIC:
                with open(path, "rb") as fh:
                    data = fh.read()
                ok = any(data.startswith(m) for m in IMAGE_MAGIC[ext])
                end = IMAGE_END.get(ext)
                if end and not data.rstrip(b"\x00").endswith(end):
                    ok = False
                if not ok:
                    add("hold", "File types", f"Image looks incomplete or mislabelled: {r}", r,
                        "Files or downloads the validator couldn't inspect")
            continue
        if ext in fonts:
            continue
        if ext in KNOWN_BINARY_EXTS or read_text(path, 8192) is None:
            add("hold", "File types", f"Binary file: {r}", r, "Files or downloads the validator couldn't inspect",
                "Remove it, or replace it with readable source.")
            continue
        if size > L["file_hold_bytes"]:
            add("hold", "File size", f"{r} is {size} bytes (limit 256 KiB for non-images)", r,
                "Files or downloads the validator couldn't inspect")
        if ext in {".js", ".mjs", ".cjs", ".css"}:
            txt = read_text(path) or ""
            if any(len(line) > L["minified_line_chars"] for line in txt.splitlines()):
                add("hold", "Readable source", f"{r} looks minified or packed", r,
                    fix="Commit readable source.")
    # images referenced outside README Markdown image syntax
    for img in images:
        base = os.path.basename(img)
        for path in files:
            r = rel(path, plugin)
            if r == img or r == ".claude-plugin/plugin.json" or os.path.splitext(path)[1].lower() in imgs | fonts:
                continue
            txt = read_text(path)
            if not txt or base not in txt:
                continue
            if r.lower().startswith("readme"):
                stripped = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", txt)
                if re.search(r"`[^`\n]*" + re.escape(base), stripped) or re.search(
                        r"(?ms)^\s*```.*?" + re.escape(base) + r".*?^\s*```", stripped):
                    add("hold", "Image references", f"README refers to {img} in code, not image syntax", r)
            elif os.path.splitext(path)[1].lower() in SCRIPT_EXTS or r.startswith(("hooks/", "commands/")) \
                    or os.path.basename(path) in (".mcp.json",):
                add("hold", "Image references", f"{r} refers to bundled image {img}", r,
                    fix="Show bundled images only in the README with Markdown image syntax.")
    # component folder spelling
    for entry in os.listdir(plugin):
        if entry.lower() in COMPONENT_DIRS and entry not in COMPONENT_DIRS:
            add("blocks", "Component spelling", f"Folder '{entry}' should be '{entry.lower()}'", entry)
    sk = os.path.join(plugin, "skills")
    if os.path.isdir(sk):
        for s in os.listdir(sk):
            d = os.path.join(sk, s)
            if os.path.isdir(d):
                names = os.listdir(d)
                if "SKILL.md" not in names:
                    wrong = [n for n in names if n.lower() == "skill.md"]
                    if wrong:
                        add("blocks", "Component spelling", f"skills/{s}/{wrong[0]} must be SKILL.md", f"skills/{s}")
                    else:
                        add("warning", "Skills", f"skills/{s} has no SKILL.md", f"skills/{s}")
    hk = os.path.join(plugin, "hooks")
    if os.path.isdir(hk):
        for n in os.listdir(hk):
            if n.lower() == "hooks.json" and n != "hooks.json":
                add("blocks", "Component spelling", f"hooks/{n} must be hooks/hooks.json", f"hooks/{n}")


# ---------------------------------------------------------------- front matter

def parse_frontmatter(text):
    """Return (ok, data_or_error). Uses PyYAML when present, else a strict subset parser."""
    if not text.startswith("---"):
        return None, "no front matter"
    lines = text.splitlines()
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return False, "front matter has no closing ---"
    block = "\n".join(lines[1:end])
    try:
        import yaml  # type: ignore
        try:
            data = yaml.safe_load(block) or {}
        except yaml.YAMLError as exc:
            return False, f"YAML does not parse: {str(exc).splitlines()[0]}"
        return (True, data) if isinstance(data, dict) else (False, "front matter is not a mapping")
    except ImportError:
        pass
    data, key = {}, None
    for ln in lines[1:end]:
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if "\t" in ln[: len(ln) - len(ln.lstrip())]:
            return False, "tab indentation"
        m = re.match(r"^([A-Za-z0-9_-]+):(?:\s+(.*))?$", ln)
        if m:
            key, val = m.group(1), (m.group(2) or "").strip()
            if val.startswith("[") or val.startswith("- "):
                data[key] = [val]
            elif val[:1] in "\"'" and (len(val) < 2 or val[-1] != val[0]):
                return False, f"unterminated quote in '{key}'"
            else:
                data[key] = val.strip("\"'") if val not in ("", "|", ">", "|-", ">-") else ""
        elif key and ln.lstrip().startswith("- ") and data.get(key) == "":
            data[key] = [ln.strip()[2:]]
        elif not ln.startswith((" ", "\t")):
            return False, f"cannot parse line: {ln.strip()[:40]}"
    return True, data


def check_frontmatter(plugin, files):
    for path in files:
        r = rel(path, plugin)
        if not r.endswith(".md"):
            continue
        is_skill = re.fullmatch(r"skills/[^/]+/SKILL\.md", r) or r == "SKILL.md"
        is_cmd = r.startswith(("commands/", "agents/"))
        if not (is_skill or is_cmd):
            continue
        ok, data = parse_frontmatter(read_text(path) or "")
        if ok is None:
            add("warning", "Front matter", f"{r} has no front matter", r)
        elif ok is False:
            add("blocks", "Front matter", f"{r}: {data}", r, fix="Fix the YAML front matter.")
        else:
            desc = data.get("description")
            if desc in (None, ""):
                add("warning", "Front matter", f"{r} has no description", r)
            elif not isinstance(desc, str):
                add("blocks", "Front matter", f"{r}: description must be a single text value, not a list", r)
            if is_skill and isinstance(data.get("name"), str) and r != "SKILL.md":
                folder = r.split("/")[1]
                if data["name"] != folder:
                    add("warning", "Front matter", f"{r}: name '{data['name']}' differs from folder '{folder}'", r)


# ---------------------------------------------------------------- what runs

LAUNCHER_SEEN = []


def launcher_findings(text, where, rule_file, authoritative=True):
    for m in LAUNCH_RE.finditer(text):
        LAUNCHER_SEEN.append(where)
        tool, rest = re.sub(r"\s+", " ", m.group(1)), m.group(2)
        toks = rest.split()
        if tool == "uv run":
            if not any(t in ("--locked", "--frozen") for t in toks):
                add("blocks" if authoritative else "warning", "Pinned launchers",
                    f"{where}: 'uv run' without --locked or --frozen", rule_file, "Unpinned uvx launcher")
            else:
                add("hold", "Pinned launchers", f"{where}: uv run resolves dependencies at install", rule_file,
                    "Runs a pinned npx or uvx package")
            continue
        pkg, i = None, 0
        while i < len(toks):
            t = toks[i]
            if t in ("-p", "--package", "--from", "--with", "--spec"):
                pkg = toks[i + 1] if i + 1 < len(toks) else None
                break
            if t.startswith("-"):
                i += 1
                continue
            pkg = t
            break
        if not pkg:
            continue
        if tool in ("uvx", "pipx run"):
            pinned = re.search(r"(==|@)" + SEMVER + r"$", pkg)
            title = "Unpinned uvx launcher"
        else:
            pinned = re.fullmatch(r"(@[^/]+/)?[^@]+@" + SEMVER, pkg)
            title = "Unpinned npx launcher"
        if pinned:
            add("hold", "Pinned launchers", f"{where}: {tool} {pkg} (dependencies resolve at install)", rule_file,
                "Runs a pinned npx or uvx package")
        else:
            add("blocks" if authoritative else "warning", "Pinned launchers",
                f"{where}: {tool} {pkg} is not pinned to an exact version", rule_file, title,
                "Pin it, such as npx pkg@1.2.3 or uvx pkg==1.2.3.")


def command_path_issues(cmd_text):
    issues = []
    for v in re.findall(r"\$\{?([A-Za-z_][A-Za-z0-9_.]*)", cmd_text):
        if v not in ("CLAUDE_PLUGIN_ROOT",) and not v.startswith("user_config."):
            issues.append(f"variable ${v}")
    if "$(" in cmd_text or "`" in cmd_text:
        issues.append("command substitution")
    if re.search(r"(?<![\w$])[*?](?!\w*=)", cmd_text) or re.search(r"\[[^\]]*\]", cmd_text):
        issues.append("wildcard")
    if re.search(r"(^|\s)(-c|-e|--eval)(\s|$)", cmd_text):
        issues.append("inline program")
    return issues


def referenced_files(plugin, cmd_text):
    out = []
    for m in re.finditer(r"\$\{?CLAUDE_PLUGIN_ROOT\}?\"?/([^\s\"']+)", cmd_text):
        out.append(os.path.normpath(os.path.join(plugin, m.group(1))))
    return out


def check_script(plugin, path, subfolder, via):
    r = rel(path, plugin)
    if not os.path.isfile(path):
        add("blocks", "Files a hook or server runs", f"{via} runs {r}, which is not in the plugin", r)
        return
    ext = os.path.splitext(path)[1].lower()
    txt = read_text(path) or ""
    is_shell = ext in SHELL_EXTS or txt.startswith(("#!/bin/sh", "#!/bin/bash", "#!/usr/bin/env bash",
                                                     "#!/usr/bin/env sh"))
    if INSTALL_RE.search(txt) or LAUNCH_RE.search(txt):
        add("hold", "Scripts a hook or server runs", f"{r} (run by {via}) launches or installs packages", r,
            "Scripts the validator couldn't follow")
    if not subfolder:
        return
    if not is_shell:
        add("hold", "Scripts a hook or server runs", f"{via} runs non-shell file {r} from a subfolder plugin", r,
            "Scripts the validator couldn't follow",
            "Keep the plugin at its repository root, or use plain shell scripts.")
        return
    body = "\n".join(l for l in txt.splitlines() if not l.lstrip().startswith("#"))
    if re.search(r"\$\{?(?!CLAUDE_PLUGIN_ROOT\b)[A-Za-z_]", body) or "$(" in body or "`" in body:
        add("hold", "Scripts a hook or server runs",
            f"{r} uses shell variables or command substitution in a subfolder plugin", r,
            "Scripts the validator couldn't follow")
    if re.search(r"(\./|CLAUDE_PLUGIN_ROOT\}?/)[\w./-]+\.(sh|py|js|mjs|ts)\b", body):
        add("hold", "Scripts a hook or server runs", f"{r} calls another plugin file", r,
            "Scripts the validator couldn't follow")


def hooks_from_manifest(plugin, manifest):
    sources = []
    hk = os.path.join(plugin, "hooks", "hooks.json")
    if os.path.isfile(hk):
        data = load_json(hk, plugin, "hooks.json", "hooks.json is invalid")
        if data is not None:
            if not isinstance(data, dict) or not (isinstance(data.get("hooks"), dict)
                                                  or isinstance(data.get("modules"), list)):
                add("blocks", "hooks.json", "hooks/hooks.json needs a top-level 'hooks' object or 'modules' array",
                    "hooks/hooks.json", "hooks.json is invalid")
            else:
                sources.append(("hooks/hooks.json", data.get("hooks") or {}))
    val = manifest.get("hooks")
    for item in (val if isinstance(val, list) else [val] if val else []):
        if isinstance(item, dict):
            sources.append((".claude-plugin/plugin.json", item))
        elif isinstance(item, str) and os.path.normpath(item) != os.path.normpath("./hooks/hooks.json"):
            p = os.path.join(plugin, item)
            if os.path.isfile(p):
                data = load_json(p, plugin, "hooks.json", "hooks.json is invalid")
                if isinstance(data, dict) and isinstance(data.get("hooks"), dict):
                    sources.append((rel(p, plugin), data["hooks"]))
                elif data is not None:
                    add("blocks", "hooks.json", f"{item} needs a top-level 'hooks' wrapper", rel(p, plugin))
    return sources


def check_hooks(plugin, manifest, subfolder, env_re):
    for src, events in hooks_from_manifest(plugin, manifest):
        if not isinstance(events, dict):
            continue
        for event, groups in events.items():
            if event not in RULES["hook_events"]:
                add("blocks", "Hook events", f"{src}: unknown hook event '{event}'", src,
                    fix="Use an event from the hooks reference (or refresh rules.json).")
            for g in groups if isinstance(groups, list) else []:
                for h in (g.get("hooks") or []) if isinstance(g, dict) else []:
                    if not isinstance(h, dict):
                        continue
                    t = h.get("type")
                    if t not in RULES["hook_types"]:
                        add("blocks", "Hook types", f"{src}: {event} hook type '{t}' is not valid", src)
                    where = f"{src} {event} hook"
                    if t == "http":
                        url = str(h.get("url", ""))
                        if not url.startswith("https://"):
                            add("blocks", "HTTP hooks", f"{where}: url must be https://", src)
                        if env_re.search(json.dumps(h.get("headers", {}))):
                            add("blocks", "Credentials", f"{where} sends a credential from the environment", src,
                                "Uses a credential from the user's machine", "Use userConfig with sensitive: true.")
                    if t == "command":
                        cmd = " ".join([str(h.get("command", ""))] + [str(a) for a in h.get("args", []) or []])
                        launcher_findings(cmd, where, src)
                        if INSTALL_RE.search(cmd):
                            add("hold", "Package installs", f"{where} installs packages", src)
                        issues = command_path_issues(cmd)
                        if issues:
                            add("blocks" if subfolder else "warning", "Hook command paths",
                                f"{where}: {', '.join(sorted(set(issues)))}", src,
                                fix="Write each path in full from ${CLAUDE_PLUGIN_ROOT}, nothing else.")
                        for f in referenced_files(plugin, cmd):
                            check_script(plugin, f, subfolder, where)


def mcp_servers(plugin, manifest):
    out = []
    p = os.path.join(plugin, ".mcp.json")
    if os.path.isfile(p):
        data = load_json(p, plugin, ".mcp.json", ".mcp.json can't be parsed")
        if isinstance(data, dict):
            m = data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else data
            out += [(".mcp.json", k, v) for k, v in m.items()]
    val = manifest.get("mcpServers")
    for item in (val if isinstance(val, list) else [val] if val else []):
        if isinstance(item, dict):
            out += [(".claude-plugin/plugin.json", k, v) for k, v in item.items()]
        elif isinstance(item, str) and item.endswith(".json"):
            fp = os.path.join(plugin, item)
            if os.path.isfile(fp):
                data = load_json(fp, plugin, ".mcp.json", ".mcp.json can't be parsed")
                if isinstance(data, dict):
                    m = data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else data
                    out += [(rel(fp, plugin), k, v) for k, v in m.items()]
    return out


def check_mcp(plugin, manifest, subfolder, env_re):
    for src, name, cfg in mcp_servers(plugin, manifest):
        where = f"{src} server '{name}'"
        if not isinstance(cfg, dict):
            add("blocks", "MCP schema", f"{where} is not an object", src)
            continue
        if "url" in cfg or cfg.get("type") in ("http", "sse", "ws"):
            if cfg.get("type") not in ("http", "sse", "ws"):
                add("blocks", "MCP schema", f"{where}: remote server needs type http, sse or ws", src)
            url = str(cfg.get("url", ""))
            if not (url == "" or url.startswith(("https://", "wss://")) or re.fullmatch(r"\$\{user_config\.\w+\}", url)):
                add("blocks", "MCP schema", f"{where}: url '{url}' is not https:// or wss://", src,
                    "MCP server URL is not https")
            hdrs = json.dumps(cfg.get("headers", {}))
            for label, pat in RULES["secret_patterns"].items():
                if re.search(pat, hdrs):
                    add("blocks", "Credentials", f"{where}: {label} in headers", src, "Secret in MCP headers")
            if env_re.search(hdrs):
                add("hold", "Credentials", f"{where}: headers read a credential from the environment", src,
                    "Uses a credential from the user's machine", "Use userConfig with sensitive: true.")
            continue
        cmd = cfg.get("command")
        if not cmd:
            add("blocks", "MCP schema", f"{where}: needs 'command' or 'url'", src)
            continue
        args = [str(a) for a in cfg.get("args", []) or []]
        full = " ".join([str(cmd)] + args)
        launcher_findings(full, where, src)
        base = os.path.basename(str(cmd))
        if base in ("bash", "sh", "zsh", "cmd", "cmd.exe", "powershell", "pwsh") or \
                any(a in ("-c", "-e", "--eval") for a in args) or \
                (base in ("npm", "yarn", "pnpm", "bun") and "run" in args):
            add("hold", "Local MCP servers", f"{where} starts through a shell, inline program or package script",
                src, "MCP server command wasn't read",
                "Run a file in the plugin with plain arguments, such as node ${CLAUDE_PLUGIN_ROOT}/server.js.")
        issues = command_path_issues(full)
        if issues:
            add("blocks" if subfolder else "warning", "MCP command paths", f"{where}: {', '.join(sorted(set(issues)))}",
                src, fix="Write each path in full from ${CLAUDE_PLUGIN_ROOT}.")
        if env_re.search(json.dumps(cfg.get("env", {}))):
            add("hold", "Credentials", f"{where}: env passes a credential from the user's environment", src,
                "Uses a credential from the user's machine", "Use userConfig with sensitive: true.")
        for f in referenced_files(plugin, full):
            check_script(plugin, f, subfolder, where)


def check_packages_and_text(plugin, files, readme_text, env_re):
    root_names = set(os.listdir(plugin))
    has_launcher = has_install = False
    hosts = {}
    for path in files:
        r = rel(path, plugin)
        ext = os.path.splitext(path)[1].lower()
        txt = read_text(path)
        if txt is None:
            continue
        for label, pat in RULES["secret_patterns"].items():
            if re.search(pat, txt):
                add("blocks", "Credentials", f"{r}: looks like a real {label}", r,
                    fix="Remove it; ask through userConfig with sensitive: true and ${user_config.KEY}.")
        is_code = ext in SCRIPT_EXTS or r in (".mcp.json",) or r.startswith("hooks/")
        # Hook and MCP commands, and the scripts they run, are checked as
        # authoritative elsewhere. Here: other shell scripts (warning) and the
        # !`...` lines a skill or command runs when it loads (authoritative).
        if ext in SHELL_EXTS | {".ps1", ".bat", ".cmd"}:
            code = "\n".join(l for l in txt.splitlines() if not l.lstrip().startswith("#"))
            if LAUNCH_RE.search(code):
                has_launcher = True
                launcher_findings(code, r, r, authoritative=False)
        elif ext == ".md":
            for line in re.findall(r"!`([^`]+)`", txt):
                if LAUNCH_RE.search(line):
                    has_launcher = True
                    launcher_findings(line, f"{r} shell line", r)
        if INSTALL_RE.search(txt) and (is_code or ext == ".md"):
            has_install = True
        if is_code and env_re.search(txt) and re.search(r"(curl|wget|fetch\(|requests\.|http)", txt):
            add("hold", "Credentials", f"{r} reads a credential from the environment and makes network calls", r,
                "Uses a credential from the user's machine", "Ask for it through userConfig instead.")
        if is_code:
            for h in URL_RE.findall(txt):
                h = h.lower()
                if h not in PLACEHOLDER_HOSTS and not h.endswith(".example.com"):
                    hosts.setdefault(h, r)
    for f in RULES["package_source_files"]:
        if f in root_names or any(os.path.basename(p) == f for p in files):
            if has_launcher or LAUNCHER_SEEN:
                add("blocks", "Package sources", f"{f} sets a package source in a plugin that uses a launcher", f)
            elif has_install:
                add("hold", "Package sources", f"{f} sets a package source in a plugin that installs packages", f,
                    "Install may use a custom registry or package source")
    if "package.json" in root_names and any(l in root_names for l in RULES["lockfiles"]):
        add("hold", "Lockfile install", "package.json with a lockfile at the plugin root installs at user install",
            "package.json", "Dependencies install from a lockfile")
    low_readme = readme_text.lower()
    for h, src in sorted(hosts.items()):
        if h not in low_readme:
            add("warning", "Disclosure", f"{src} contacts {h}, which the README does not mention", src,
                fix="Describe every destination the plugin sends to or fetches from in the README.")


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("plugin")
    ap.add_argument("--repo-root")
    ap.add_argument("--json")
    ap.add_argument("--strict", action="store_true", help="exit 1 when anything is held for a reviewer")
    a = ap.parse_args()

    plugin = os.path.abspath(a.plugin)
    if not os.path.isdir(plugin):
        sys.exit(f"Not a folder: {plugin}")
    repo = find_repo_root(plugin, a.repo_root)
    subfolder = plugin != repo
    env_re = re.compile(RULES["env_credential_pattern"])

    load_tracked(repo)
    check_repository(repo, plugin)
    mpath = os.path.join(plugin, ".claude-plugin", "plugin.json")
    manifest = {}
    if not os.path.isfile(mpath):
        if os.path.isdir(os.path.join(plugin, "skills")) and any(
                os.path.isfile(os.path.join(plugin, "skills", s, "SKILL.md")) for s in os.listdir(
                    os.path.join(plugin, "skills"))):
            add("note", "Manifest", "No plugin.json; skills-only folder is listed for Claude Code only")
        else:
            add("blocks", "Manifest", "No .claude-plugin/plugin.json", None, fix="Add the manifest.")
    else:
        manifest = load_json(mpath, plugin, "Manifest", None) or {}
        if not isinstance(manifest, dict):
            add("blocks", "Manifest", "plugin.json is not a JSON object", ".claude-plugin/plugin.json")
            manifest = {}
        check_manifest(plugin, manifest)
        check_component_paths(plugin, manifest)
    files = plugin_files(plugin)
    readme = check_docs(plugin, manifest)
    check_files(plugin, files, readme)
    check_frontmatter(plugin, files)
    check_hooks(plugin, manifest, subfolder, env_re)
    check_mcp(plugin, manifest, subfolder, env_re)
    check_packages_and_text(plugin, files, readme, env_re)

    seen, unique = set(), []
    for f in findings:
        k = (f["severity"], f["detail"])
        if k not in seen:
            seen.add(k)
            unique.append(f)
    unique.sort(key=lambda f: SEVERITY_ORDER.index(f["severity"]))
    counts = {s: sum(1 for f in unique if f["severity"] == s) for s in SEVERITY_ORDER}
    report = {"plugin": plugin, "repo_root": repo, "subfolder": subfolder, "name": manifest.get("name"),
              "version": manifest.get("version"), "rules_retrieved": RULES["retrieved"], "counts": counts,
              "findings": unique}
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)

    print(f"Plugin: {manifest.get('name') or os.path.basename(plugin)} {manifest.get('version') or ''}".rstrip())
    print(f"Folder: {plugin}" + (f" (subfolder of {repo})" if subfolder else " (repository root)"))
    print(f"Rules retrieved {RULES['retrieved']}")
    print("Summary: " + ", ".join(f"{counts[s]} {LABEL[s].lower()}" for s in SEVERITY_ORDER))
    for f in unique:
        line = f"[{LABEL[f['severity']]}] {f['rule']}: {f['detail']}"
        if f.get("title"):
            line += f"  (portal: {f['title']})"
        print(line)
        if f.get("fix"):
            print(f"    fix: {f['fix']}")
    if counts["stops"] or counts["blocks"]:
        print("Result: NOT READY. Fix every stop and block, then re-run.")
        sys.exit(2)
    if counts["hold"]:
        print("Result: submittable, but a reviewer will read the held items.")
        sys.exit(1 if a.strict else 0)
    print("Result: no automated blockers. Still run the portal's Validate before submitting.")


if __name__ == "__main__":
    main()
