---
name: create
description: "Creates a new Claude plugin that meets Anthropic's plugin directory standards from the first commit: a distinctive name, complete manifest, README of at least 40 words that discloses behaviour, licence, clean layout and skills with valid front matter. Scaffolds deterministically from a spec, guides authoring, and finishes with the check skill as the quality gate. Use when the user wants to create, build, scaffold or start a plugin, package skills as a plugin, or prepare a new plugin for the directory or a marketplace. Triggers: 'create a plugin', 'new plugin', 'scaffold a plugin', 'turn these skills into a plugin', 'make a plugin for the directory'."
---

# Plugin Create

Builds a plugin that passes the directory's automated checks on day one.
Scripts do the scaffolding and validation; the model designs and writes content.

## Workflow

```
- [ ] Step 1: Gather requirements
- [ ] Step 2: Design (read references/design-rules.md)
- [ ] Step 3: Write spec.json and scaffold
- [ ] Step 4: Author content
- [ ] Step 5: Quality gate with the check skill
- [ ] Step 6: Hand over
```

**Step 1: Requirements.** Establish what the plugin does, its skills and when
each triggers, what it runs, sends and fetches, any credentials it needs, the
surfaces it targets (Claude Code, claude.ai, Cowork), and who publishes it.

**Step 2: Design.** Read [references/design-rules.md](references/design-rules.md)
and choose components and a name that avoid blocks and holds by construction.

**Step 3: Scaffold.** Write a spec (template:
[assets/spec.example.json](assets/spec.example.json)) and run:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/create/scripts/scaffold_plugin.py spec.json <output-parent-dir>
```

It refuses reserved, misleading or malformed names, and writes the manifest,
README skeleton, LICENSE, CHANGELOG, `.gitignore` and one SKILL.md per skill.

**Step 4: Author.** Replace every TODO. Fill the README's "What this plugin
runs, sends and fetches" section honestly. Put deterministic work in scripts
run from SKILL.md, not in prose the model re-reads each time. If
`net-positive-skillify:create` is installed, it can author each skill.

**Step 5: Quality gate.** Run the check skill on the new folder. A new plugin
should have no stops, blocks or warnings. Fix anything reported now.

**Step 6: Hand over.** Give the folder path, the check result, and next steps:
push to its own public repository, then submit from claude.ai/directory/manage.
