# Design rules

Choices that keep a plugin clear of the directory's blocks and reviewer holds.

## Name

- Lowercase letters, digits and hyphens, 64 characters or fewer.
- Built around the author's own distinctive product or project word. Never
  `claude`, `anthropic`, `official`, `plugin`, `mcp` or `test` alone, never a
  `claude-` or `anthropic-` prefix, and not only generic words.
- `displayName` and `author.name` in one writing system, nothing that implies
  Anthropic endorsement or another brand.

## Layout

- Keep the plugin at the root of its own repository. A subfolder plugin is held
  whenever a hook or MCP server runs a non-shell file.
- Only text files, complete PNG, JPEG, GIF, WebP or SVG images, and fonts.
  Non-image files under 256 KiB, 512 files at most. No `.zip`, `.skill`,
  `.pdf` or `.ico`: ship downloads as GitHub Releases.
- No symbolic links, submodules or Git LFS. No `.DS_Store` and friends (the
  scaffolded `.gitignore` covers them).
- No `bin/` folder if the plugin should install on claude.ai or Cowork.
- Prefer `skills/` over `commands/`. Spell component folders exactly.

## What runs

- Prefer scripts that `SKILL.md` tells Claude to run; they are not part of the
  hook and server checks.
- Avoid package launchers (`npx`, `uvx` and similar). If unavoidable, pin an
  exact version, and expect a reviewer hold. No `.npmrc` or other registry
  configuration beside them.
- Hooks and MCP servers: run a file in the plugin with plain arguments, every
  path written from `${CLAUDE_PLUGIN_ROOT}`, no other variables, wildcards,
  `-c` programs, `npm run` or shells.
- Remote MCP servers: `type` of `http`, `sse` or `ws` and an `https://` or
  `wss://` URL.

## Credentials

- Ask through `userConfig` with `sensitive: true`; reference as
  `${user_config.KEY}`. Never read `$GITHUB_TOKEN` or similar from the
  environment, not even in README examples.

## README

- At least 40 words outside code blocks, and a section that discloses
  everything the plugin runs, sends and fetches.
- Bundled images only with Markdown image syntax.
