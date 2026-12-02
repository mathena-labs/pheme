# Contributing to Pheme

Thanks for helping. Pheme is a defensive watch-and-warn tool, and a piece of the Phylakes, Mathena Labs' family of open-source AI security tools. Please read the [code of conduct](CODE_OF_CONDUCT.md) before participating.

Pheme reads public registry metadata. It does not install packages. A finding is a warning about a name, not a statement about a maintainer. Changes should keep that promise: no install commands, no publisher fields in reports, and no corpus name without a public source.

## Setup

Python 3.11 or newer.

```bash
pip install -e ".[dev]"
ruff check pheme tests
pytest
```

Tests set `PHEME_FORBID_NETWORK=1`. A client with no mock transport raises, so a new test cannot call PyPI or npm by accident. `pheme check examples --fixture examples/registry.json --no-write` exits 2 because the demo names are supposed to fail the default `high` gate.

This repo's pre-commit config runs Ruff. It does not run Pheme against a registry.

```bash
pip install pre-commit
pre-commit install
```

## Adding a corpus name

Edit `corpus/slopsquat.yml`. Read [docs/checks.md](docs/checks.md) first.

- Include `name`, `ecosystem`, `intended`, a `note`, and a `sources` list. Every source needs a public `https` URL.
- The note should say what the sources recorded. It should not say the current publisher is malicious.
- Add a test that the name fires `PHEME-SLOP-001`, including the case where the registry returns 404.
- Do not put a live token, a customer project, or a private package name in the repo.

A new popular library belongs in `corpus/popular.yml`. Use `tier: general` for a high-traffic package outside the AI list, and `tier: trusted` for a real neighbor that should not become an anchor. Names shorter than five characters are trusted and are not typo anchors. Say so in the pull request if you add one.

## Checks and HTTP

The check ids and their wording live in `corpus/checks.yml`. Behavior lives in `pheme/check.py` and `pheme/watch.py`. A new threshold needs a flag, a row in the README table, a line in `docs/checks.md`, and a test.

Every registry request goes through `pheme/http.py`. Pass an `httpx` transport in tests. Do not add a second HTTP stack. If you add an endpoint, stub it in `pheme/fixture.py` and document it in the README. Keep requests serial, and keep the default delay.

## Pull requests

- Keep the diff focused on one change.
- Run `ruff check pheme tests` and `pytest`.
- If a finding's wording changed, paste the new sample. The checked-in demo is `examples/sample-report.md`. `tests/test_cli.py` compares it to a fixture run, so regenerate it when the wording changes:

  ```bash
  pheme check examples --fixture examples/registry.json --format markdown --fail-on high --no-write > examples/sample-report.md
  ```

- Do not publish to PyPI or push a release tag as part of a contribution. Maintainers cut releases separately.

## Issues

- A crash, a missed file, or a bad report: use the bug template.
- A new hallucinated name: use the corpus template, with the public source.
- Anything else: use the feature template.
- A vulnerability: do not open a public issue. Follow [SECURITY.md](SECURITY.md).

## License

By contributing you agree that your work is licensed under the Apache License 2.0, the same license as the rest of the repository.
