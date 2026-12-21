# Refresh the rules

The validator's rules are data in `skills/check/scripts/rules.json`. Refresh
them from Anthropic's pages, never from memory.

1. Fetch each URL in `rules.json` `sources` fresh (WebFetch or a browser).
2. Compare each table in the pre-submission checklist with the validator's
   findings. For each difference, decide:
   - a changed number, word list, hook event or manifest key: edit
     `rules.json` only;
   - a new kind of check, or a changed result (such as warning to blocks):
     edit `validate_plugin.py` and add a case to `tests/test_validator.py`;
   - a judgement item: edit `skills/check/references/judgement-checks.md`.
3. Set `retrieved` to today's date.
4. Run `python3 -m unittest discover -s tests` from the kit's root; all pass.
5. Bump the kit's own version with `bump_version.py` (minor for new checks,
   patch for data-only changes) and note what changed.
