---
name: check
description: "Checks a Claude plugin against Anthropic's plugin directory pre-submission checklist before it is submitted or released. A deterministic script reports every finding with the directory's own result (validation stops, blocks, policy hold, warning, note) and the portal's report title, then the model reviews only the judgement items a script cannot decide. Use when the user wants to check, validate, lint or audit a plugin, get it ready for the directory, find out why the portal rejected or held it, or confirm a new version is safe to release. Triggers: 'check my plugin', 'is this plugin ready to submit', 'validate the plugin', 'pre-submission check', 'why was my plugin held', 'directory checklist'."
---

# Plugin Check

Code decides everything that can be decided mechanically; the model handles
only judgement. Never re-derive a rule by reading the checklist: run the script.

## Workflow

```
- [ ] Step 1: Run the validator
- [ ] Step 2: Run Claude Code's own schema check, if available
- [ ] Step 3: Fix stops and blocks, re-running only the validator
- [ ] Step 4: Judgement review
- [ ] Step 5: Report
```

**Step 1: Validate.** Point it at the folder that holds `.claude-plugin/plugin.json`:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/check/scripts/validate_plugin.py <plugin-dir> --json /tmp/plugin-check.json
```

Exit code 2 means stops or blocks remain, 1 (with `--strict`) means reviewer
holds, 0 means no automated blockers. The repository root comes from git; pass
`--repo-root` if the plugin is not in a git checkout. Read the printed findings,
not the script.

**Step 2: Schema check.** If `claude` is on PATH, also run
`claude plugin validate <plugin-dir>`. It catches schema errors the directory
script does not model. Skip silently if it is not installed.

**Step 3: Fix.** Fix every `VALIDATION STOPS` and `BLOCKS` finding with targeted
edits, then re-run Step 1. Do not fix holds by hiding behaviour: a hold is
acceptable when the README discloses it. Ask before deleting user files, such as
packaged `.zip` or `.skill` downloads; suggest moving them to GitHub Releases.

**Step 4: Judgement review.** Work through
[references/judgement-checks.md](references/judgement-checks.md). These are the
items a reviewer or the security scan decides and a script cannot: whether the
README truly discloses what the plugin runs, sends and fetches; brand or name
confusion; directory policy; whether the plugin improves output. If
`net-positive-skillify:review` is installed, offer it for each skill's run-time
efficiency.

**Step 5: Report.** Lead with the result (not ready, submittable with holds, or
no automated blockers), then list remaining findings by severity with their
fixes. Remind the user that the developer portal's **Validate** at
claude.ai/directory/manage is the authoritative check.

## When the rules change

The rules are data in `scripts/rules.json`, dated by `retrieved`. If that date
is more than about 60 days old, or the portal reports something the script did
not, use the maintain skill's refresh procedure before relying on a clean result.
