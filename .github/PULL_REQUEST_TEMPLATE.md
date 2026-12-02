## What changed

<!-- One short paragraph. Name the check ids if you added or edited rules or corpus entries. -->

## How to test

- [ ] `ruff check pheme tests`
- [ ] `pytest`
- [ ] `pheme check examples --fixture examples/registry.json --no-write` still reports `PHEME-SLOP-001` and exits 2

## Names and secrets

- [ ] No live token, webhook secret, or customer package list is in the diff.
- [ ] A new corpus name has a public source URL.
- [ ] The wording does not call a maintainer an attacker.

## Notes

<!-- Anything a reviewer should know. Paste a redacted sample if a finding's wording changed. -->
