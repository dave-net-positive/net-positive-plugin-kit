---
name: maintain
description: "Maintains a Claude plugin after release: bumps its version everywhere it is recorded, re-runs the directory checks before each release, and refreshes the plugin kit's own rules when Anthropic's checklist changes. Uses scripts for every mechanical step. Use when the user wants to release, version, update or publish a new version of a plugin, prepare a plugin update for the directory, or update the directory rules. Triggers: 'bump the version', 'release a new version', 'update my plugin', 'ship this plugin update', 'refresh the checklist rules', 'has the directory checklist changed'."
---

# Plugin Maintain

Two jobs: releasing a plugin version, and keeping the kit's rules current.

## Release a version

```
- [ ] Step 1: Check (run the check skill; fix stops and blocks)
- [ ] Step 2: Bump the version
- [ ] Step 3: Review the diff and changelog
- [ ] Step 4: Hand over for commit, tag and push
```

**Step 2.** Choose `patch` for fixes, `minor` for new behaviour, `major` for
breaking changes. Dry run first, then for real:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/maintain/scripts/bump_version.py <plugin-dir> minor --note "What changed" --dry-run
python3 ${CLAUDE_PLUGIN_ROOT}/skills/maintain/scripts/bump_version.py <plugin-dir> minor --note "What changed"
```

It updates `plugin.json`, any matching `marketplace.json` entry and
`CHANGELOG.md`. Raise the version on every release: the directory scans each
new commit on the tracked branch, and installed users only update when the
version changes.

**Step 4.** Merging to the tracked branch publishes the update after the scan;
no resubmission is needed. If the README's disclosure section changed, say so
in the changelog.

## Refresh the rules

Follow [references/refresh-rules.md](references/refresh-rules.md) when
`skills/check/scripts/rules.json` is more than about 60 days old, the portal
reports a finding the validator missed, or the user asks.
