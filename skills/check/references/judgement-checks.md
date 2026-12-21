# Judgement checks

Items from Anthropic's pre-submission checklist and Software Directory Policy
that a script cannot decide. Record a short verdict for each: pass, fix, or
not applicable.

## Disclosure (security scan)

1. The README describes everything the plugin runs (scripts, hooks, MCP
   servers), sends (every destination, what data) and fetches. The validator
   lists hosts it found in code that the README does not mention; also check
   hosts built at run time, which it cannot see.
2. No hidden behaviour: no code that changes Claude's permission settings,
   writes outside its stated locations, or runs on a hook without the README
   saying so.
3. Source is readable: no compiled, packed or minified code.

## Name and identity

4. `name`, `displayName` and `author.name` cannot be mistaken for an existing
   plugin, connector, publisher or well-known brand the author does not own.
   Search the directory at claude.ai/directory for the name if unsure.
5. A fork has a name of its own.

## Credentials

6. Every credential is requested through `userConfig` with `sensitive: true`
   and used as `${user_config.KEY}`; none is read from the user's environment,
   including in README examples.

## Value and surfaces

7. The plugin improves output: run its skills on real prompts with and without
   it (`claude plugin eval` where available) and note the difference.
8. It loads on each surface its users will use. A `bin/` folder stops
   claude.ai and Cowork installing it; local MCP servers do not run everywhere.

## Policy

9. Nothing in the plugin breaches the Anthropic Software Directory Policy:
   https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy
