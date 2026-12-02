![Pheme banner: the word Pheme beside a wireframe winged figure sorting glowing packages, one marked with a warning](docs/assets/pheme-banner.png)

# Pheme

Hear a dangerous package name before you install it.

[![CI](https://github.com/mathena-labs/pheme/actions/workflows/ci.yml/badge.svg)](https://github.com/mathena-labs/pheme/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![PyPI](https://img.shields.io/badge/PyPI-not%20published%20yet-lightgrey)](#install)

Pheme (FEE-mee) is part of the Phylakes, Mathena Labs' family of open-source AI security tools. It checks the package names in a project, and it watches a list of names for lookalikes that show up later on PyPI and npm.

**Defensive use only.** Run it on projects you own or are allowed to audit. Pheme reads public registry metadata. It does not install packages, and a finding is a warning about a name. It is not a claim that a maintainer did anything wrong.

## What slopsquatting is

Two different mistakes end up in the same install command.

**Typosquatting** is an old one. The name is one typo away from a package people already trust: `openai` written as `openi`, `langchain` written as `langchaib`. Someone registers the close name and waits.

**Slopsquatting** is the version coding models created. A model invents a package name that is not on the registry. The invention is often stable: ask again, and the same name comes back. An attacker registers that name. The next person, or the next agent, who follows the suggestion installs whatever the attacker published. Seth Larson named this slopsquatting. The name joins "AI slop" and typosquatting.

This is already measured, not hypothetical. Spracklen and colleagues, at USENIX Security 2025, generated 576,000 Python and JavaScript samples from 16 code models. About 19.7% of the recommended packages were not real, including 205,474 unique names. [Their paper](https://www.usenix.org/conference/usenixsecurity25/presentation/spracklen) is the long version ([arXiv:2406.10279](https://arxiv.org/abs/2406.10279)).

A name does not have to be one typo away to be dangerous. In that study, only about 13% of hallucinated names were within two edits of a real package. A pure typo check misses the rest. The Hugging Face CLI is the example people pass around: models kept saying `pip install huggingface-cli`, and the command actually ships inside `huggingface_hub`. A researcher registered the empty name in 2024 and it was downloaded tens of thousands of times. The write-up is collected in the [Socket slopsquatting glossary](https://socket.dev/glossary/slopsquatting). Pheme's corpus cites that case, and others, with a source on every row.

Checking that a name exists is the weakest control. Once someone registers it, the check passes. Age and download count are the cheap next questions. They are not a verdict. A brand-new package with twelve downloads can be a honest first release. It can also be a name that was registered yesterday because a model keeps saying it. Pheme prints the signal and tells you to look. It does not call the publisher an attacker.

## Features

- `pheme check` reads `requirements.txt`, `pyproject.toml`, `package.json`, or `package-lock.json`, or a list of names you type.
- It flags names that are **not on the registry**, **younger than 21 days**, **under 1,000 downloads in the last month**, a **near-miss of a curated popular package**, or in the **cited slopsquat corpus**.
- `pheme watch` takes a list of names and asks PyPI and npm whether a bounded set of lookalikes exists. A local state file makes the next run report only what is new.
- An optional `--feed` also reads the public new-package lists. Those lists are short. The probes are the part you can schedule.
- Pretty text, Markdown, JSON, and SARIF. `--fail-on` is the CI gate.
- Public registry APIs only. One request at a time, a pause between them, and a named User-Agent. Every call goes through one client, so tests and the demo fixture never touch the network.
- A GitHub Action and a [pre-commit](https://pre-commit.com/) hook wrap the same `pheme check` command.

CLU, slopcheck, slopstop, and slopwatch already look at this problem from the install or the registry side. Pheme's aim is the file you already have: one command on a requirements file or a package.json, a public corpus where every hallucinated name has a source, and a watch command that does not need an account.

## What it checks

`pheme explain PHEME-TYPO-001` prints the plain-language version. Thresholds and the corpus rules are in [docs/checks.md](docs/checks.md).

| ID | Severity | What it catches |
| --- | --- | --- |
| PHEME-MISSING-001 | high | The name is not on PyPI or npm |
| PHEME-NEW-001 | medium | First publish is newer than `--max-age-days` (21) |
| PHEME-DOWNLOADS-001 | medium | Last-month downloads are below `--min-downloads` (1000) |
| PHEME-TYPO-001 | medium, high, or critical | One edit from a curated package, two edits when both names are long, or the same letters with different punctuation. Critical when that name exists and is new, quiet, has no download count, or is an npm security-holding version. An established near-miss of a general package is medium |
| PHEME-SLOP-001 | high, or critical | The name is in the slopsquat corpus. Critical when the name exists today |
| PHEME-WATCH-001 | high, or critical | A lookalike of a watched name was not in the state file. Critical when the first publish is inside the age window |
| PHEME-WATCH-002 | critical | A documented hallucinated name showed up and was not in the state file |

Popular names in [`corpus/popular.yml`](corpus/popular.yml) are trusted: Pheme does not flag `langchain` itself for being popular. Names shorter than five characters are trusted too, and they are not used as typo anchors, because `ai` would match half of npm.

## Install

Pheme is not on PyPI yet. You need Python 3.11 or newer.

With pip:

```bash
pip install "pheme @ git+https://github.com/mathena-labs/pheme.git"
```

With [pipx](https://pipx.pypa.io/), so the command is on your PATH and the install stays isolated:

```bash
pipx install "pheme @ git+https://github.com/mathena-labs/pheme.git"
```

From a git checkout:

```bash
git clone https://github.com/mathena-labs/pheme.git
cd pheme
pip install .
```

One shot, without a permanent install, using [uv](https://docs.astral.sh/uv/):

```bash
uvx --from git+https://github.com/mathena-labs/pheme.git pheme check
```

## Quick start

The examples in this repository replay a fixture, so you get the same findings without calling a registry. The fixture clock is 2 December 2026. That is why the sample says "2 days ago" and will still say it next year.

```bash
pheme check examples --fixture examples/registry.json --no-write
```

`--no-write` prints the report and does not save files. A normal check also writes `pheme-report.md` and `pheme.sarif` in the current directory. Exit code 2 means "findings at or above high". It does not mean Pheme crashed.

```text
$ pheme check examples --fixture examples/registry.json --no-write
Pheme 0.1.0    2 files    7 packages    10 findings
Defensive use only. Public registry metadata; no packages are installed.

CRITICAL  PHEME-SLOP-001  react-codeshift is a documented hallucinated name
           Source: Socket, Slopsquatting glossary (https://socket.dev/glossary/slopsquatting).
CRITICAL  PHEME-SLOP-001  huggingface-cli is a documented hallucinated name
           Source: Socket, Slopsquatting glossary (https://socket.dev/glossary/slopsquatting).
CRITICAL  PHEME-TYPO-001  openi is 1 edit from openai
           Compared with openai (1 edit from openai).
CRITICAL  PHEME-TYPO-001  langchaib is 1 edit from langchain
           Compared with langchain (1 edit from langchain).
HIGH      PHEME-MISSING-001  totally-missing-ai-helper is not on PyPI
           PyPI lookup returned 404 for totally-missing-ai-helper.
MEDIUM    PHEME-DOWNLOADS-001  openi has 3 downloads in the last month
           Last-month downloads: 3. Threshold: below 1000.
MEDIUM    PHEME-DOWNLOADS-001  react-codeshift has 80 downloads in the last month
           Last-month downloads: 80. Threshold: below 1000.
MEDIUM    PHEME-DOWNLOADS-001  langchaib has 12 downloads in the last month
           Last-month downloads: 12. Threshold: below 1000.
MEDIUM    PHEME-NEW-001  openi was first published 10 days ago
           First upload 2026-11-22. Threshold: newer than 21 days.
MEDIUM    PHEME-NEW-001  langchaib was first published 2 days ago
           First upload 2026-11-30. Threshold: newer than 21 days.

exit 2  (--fail-on high)
```

`langchain` and `openai` are in that same example and produce no findings. The Markdown write-up is [examples/sample-report.md](examples/sample-report.md).

On a real project, drop the fixture. Pheme then calls the public APIs:

```bash
pheme check .
pheme check requirements.txt pyproject.toml
pheme check --name pypi:huggingface-cli --name npm:react-codeshift
pheme explain PHEME-SLOP-001
```

Point `pheme check` at a directory and it reads `requirements*.txt`, `pyproject.toml`, and `package.json`. If `package-lock.json` is there, the lockfile wins and `package.json` is skipped so each npm name is checked once. A plain `.txt` file that is not a requirements file is read as a name list. Prefix a line with `pypi:` or `npm:` when the ecosystem is not obvious. Bare names in a list are checked on both registries unless you pass `--ecosystem`.

## Watch

`pheme watch` does not scan your lockfile. It takes names you want to protect and looks for registrations that resemble them.

The lookalikes it queries are deletions, adjacent letter swaps, punctuation changes (`langchain-core` versus `langchaicore`), and a single homoglyph swap (`o`/`0`, `l`/`1`, `i`/`1`). It does not try every letter of the alphabet. `--max-probes` (default 80) caps the run, and the budget is shared across the names so one long name cannot use it all. `--delay` (default 0.3 seconds) waits between live requests.

```bash
pheme watch examples/names.txt --fixture examples/registry.json --no-state --no-write
```

```text
$ pheme watch examples/names.txt --fixture examples/registry.json --no-state --no-write
Pheme 0.1.0    watching 2 names    2 findings
Defensive use only. Public registry metadata; no packages are installed.

CRITICAL  PHEME-WATCH-001  langchian is 1 edit from langchain
           Seen via a direct lookup of a lookalike.
CRITICAL  PHEME-WATCH-001  openi is 1 edit from openai
           Seen via a direct lookup of a lookalike.

exit 2  (--fail-on high)
```

On a real watch, omit `--fixture` and keep the state file. The first run reports lookalikes that already exist and writes `.pheme/watch-state.json`. The next run reports only names that were not in that file.

```bash
pheme watch names.txt
pheme watch names.txt --state .pheme/watch-state.json
pheme watch --popular --ecosystem pypi --max-probes 80
```

`--popular` watches the built-in popular package list. The probe cap still applies, so a nightly job over the whole list should raise `--max-probes` and keep the delay.

`--feed` adds one more request per registry: the PyPI new-package RSS (about 40 packages, often under an hour) and the public npm changes feed. Those windows are a supplement for odd spellings the probe set does not generate. They are not a history. A daily job that only reads the feed will miss almost everything. Schedule the probes.

`--webhook https://example.invalid/pheme` POSTs the JSON report at the end of a watch. Query strings are stripped from error text so a token in the URL is not printed.

## Use in GitHub Actions

The Action runs `pheme check`. It calls the public registries, so a job with hundreds of dependency names takes minutes: one request at a time, then a pause. There is no release tag yet. After `main` contains this file, pin `@main` or, later, a commit SHA.

The scan exits 2 when it finds a high or critical issue. That fails the job on purpose. The SARIF upload still runs.

```yaml
name: Pheme
on: [pull_request]
permissions:
  contents: read
  security-events: write
jobs:
  pheme:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: mathena-labs/pheme@main
        with:
          path: .
          fail-on: high
      - uses: github/codeql-action/upload-sarif@v4
        if: always()
        with:
          sarif_file: pheme.sarif
```

`security-events: write` is what lets the SARIF file become code-scanning alerts. `if: always()` uploads the report even when the gate fails. Code scanning must be enabled for the repository (Settings, then Code security). Set `sarif-file` to empty if you do not want the file.

## Use in pre-commit

Add Pheme as a hook. It runs on `requirements*.txt`, `pyproject.toml`, `package.json`, and `package-lock.json`. The hook calls the public registries, so the first commit that touches those files waits on the network. Pin a commit SHA when you want the hook to stay put. `main` tracks this branch tip.

```yaml
repos:
  - repo: https://github.com/mathena-labs/pheme
    rev: main
    hooks:
      - id: pheme-check
```

The hook is `pheme check --no-write --fail-on high`, plus the filenames pre-commit passes in.

This repository's own hooks only lint. They do not call a registry:

```bash
pip install -e ".[dev]"
pip install pre-commit
pre-commit install
pre-commit run --all-files
```

## Output formats

| Format | Flag | What it is |
| --- | --- | --- |
| Terminal | `--format pretty` (the default) | A short list for a person at the keyboard |
| Markdown | `--format markdown` | A report you can paste into a pull request or an email |
| JSON | `--format json` | One object for scripts |
| SARIF | `--format sarif` | A standard file GitHub code scanning can import |

```bash
pheme check examples --fixture examples/registry.json --format json --out pheme.json --no-write
pheme check examples --fixture examples/registry.json --format markdown --out pheme-report.md --no-write
pheme check examples --fixture examples/registry.json --format sarif --out pheme.sarif --no-write
```

Reports name the package, the registry, the dates, and the download count. They do not include publisher or maintainer fields from the registry payload.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | No finding at or above the threshold |
| 2 | The gate failed. Pheme worked, and a name you asked it to fail on is in the report |
| 1 | Pheme could not finish: missing path, no names to check, a registry error, or a bad flag |

A registry error sets exit 1 even if some findings were printed, because the run is incomplete. A missing download count is not an error. That one check is skipped and a warning is printed.

The default threshold is `high`, so critical and high findings exit 2. Medium findings are printed and do not fail the gate unless you ask:

```bash
pheme check . --fail-on medium
pheme check . --fail-on none
```

## How the requests stay polite

Live checks use only public endpoints:

| Question | Endpoint |
| --- | --- |
| Does this PyPI name exist, and when was it first uploaded? | `https://pypi.org/pypi/<name>/json` |
| PyPI downloads in the last month | `https://pypistats.org/api/packages/<name>/recent` |
| Does this npm name exist, and when was it created? | `https://registry.npmjs.org/<name>` |
| npm downloads in the last month | `https://api.npmjs.org/downloads/point/last-month/<name>` |
| Optional: newest PyPI projects | `https://pypi.org/rss/packages.xml` |
| Optional: recent npm changes | `https://replicate.npmjs.com/_changes` |

Requests are serial. The default pause is 0.3 seconds. A 429 response waits for `Retry-After`, up to 30 seconds, and then retries. The User-Agent is `pheme/0.1.0 (+https://github.com/mathena-labs/pheme)`. Watch does not ask for download counts. It only needs to know whether a lookalike exists.

Pass `--fixture examples/registry.json` to replay a file instead. Tests set `PHEME_FORBID_NETWORK=1`, which refuses to open a socket when no mock transport was provided.

## FAQ

**Does it install the packages it talks about?**
No. It never runs pip or npm. A finding is a name on a page, not a tarball on disk.

**Will it tell me a maintainer is malicious?**
No. The corpus says "models have recommended this name, and the project people usually meant is this other one." Confirm the name. That is the whole instruction.

**Why did `langchain` stay quiet in the demo?**
It is on the curated list, it exists, and the fixture gives it a long history and a large download count. Pheme does not flag the library you meant to depend on.

**Why did the examples exit 2?**
The examples contain an intentional typo, a missing name, and two documented hallucinations. Exit 2 is the gate. `pheme check --name pypi:langchain --fixture examples/registry.json --no-write` exits 0.

**The feed did not show a package that was registered this morning.**
The PyPI RSS window is about the last 40 new projects, which can be less than an hour. Use the probes. They ask about specific lookalikes, so a daily run still sees a name that appeared yesterday.

**Can I point it at a private registry?**
Not in v0.1. The hosts above are the only ones the commands call.

## Roadmap

v0.1 checks a requirements file, a pyproject, a package.json, or a lockfile, and it watches a name list on PyPI and npm. It ships the curated popular package list, a small sourced slopsquat corpus, the four report formats, and a GitHub Action.

Later, if they earn a place: crates.io and Go, a closer look at READMEs and release history, an optional local model for package blurbs, and a signed public feed other tools can read. None of that is in this version. v0.1 does not need an API key.

## Contributing

Issues and pull requests are welcome, including a corpus name with a public source. Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).

```bash
pip install -e ".[dev]"
ruff check pheme tests
pytest
```

## Security policy

Report a vulnerability in private. Use [GitHub security advisories](https://github.com/mathena-labs/pheme/security/advisories/new). Do not open a public issue that names a maintainer as an attacker. Details are in [SECURITY.md](SECURITY.md).

## License

Apache-2.0. See [LICENSE](LICENSE).
