# Net Positive Plugin Kit

Helps Claude create, check and maintain plugins that meet Anthropic's plugin
directory standards. It follows the same rule as Net Positive Skillify: if a
step can be done with code rather than the model, use code. A standard-library
Python validator applies the directory's pre-submission checklist and reports
each finding with the result the developer portal would give.

## Skills

- **net-positive-plugin-kit:create** scaffolds a directory-ready plugin from a
  spec: distinctive name, full manifest, README with a disclosure section,
  licence, changelog and skills with valid front matter, then runs the check.
- **net-positive-plugin-kit:check** runs the validator, then reviews only the
  judgement items a script cannot decide, such as disclosure and brand
  confusion. Findings are graded as validation stops, blocks, policy hold,
  warning or note, with the portal's report title and a fix.
- **net-positive-plugin-kit:maintain** bumps versions in `plugin.json`,
  `marketplace.json` and `CHANGELOG.md`, and refreshes the kit's rules when
  Anthropic changes its checklist.

The validator can also be run on its own:

```bash
python3 skills/check/scripts/validate_plugin.py path/to/plugin --json report.json
```

## What this plugin runs, sends and fetches

It runs three local Python 3 scripts (standard library only) that read the
plugin folder you point them at, and, for the scaffold and version tools,
write files inside it. The validator also calls `git rev-parse` to find the
repository root. No script makes network calls, reads credentials or sends
data anywhere. When refreshing rules, Claude fetches Anthropic's public
documentation pages listed in `skills/check/scripts/rules.json`. There are no
hooks, MCP servers or package installs.

## Relationship to Net Positive Skillify

Skillify works on individual skills (efficiency and token cost); this kit
works on whole plugins (directory compliance and release). The check and
create skills offer Skillify's review for each skill when it is installed.

## Installation

Load for one session with `claude --plugin-dir ./net-positive-plugin-kit`, or
add this repository as a plugin marketplace source.

## Limits

The validator mirrors the published checklist as of the date in `rules.json`.
The developer portal's **Validate** remains the authoritative check, and the
security scan and human review can still raise issues no script can see.

## Licence

MIT. See LICENSE.

## House style

British English. No em dashes.
