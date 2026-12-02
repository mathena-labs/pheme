# Checks

Pheme's findings are warnings about names. They are not statements about a publisher. The text of each check lives in [`corpus/checks.yml`](../corpus/checks.yml). `pheme explain PHEME-TYPO-001` prints the summary and the fix.

## Thresholds

| Flag | Default | Used by |
| --- | --- | --- |
| `--max-age-days` | 21 | `PHEME-NEW-001`, and it raises a typo or a watch hit to critical when the name is younger than this |
| `--min-downloads` | 1000 | `PHEME-DOWNLOADS-001`, last-month downloads from pypistats or the npm downloads API |
| `--max-probes` | 80 | `pheme watch` only. Shared across the watched names |
| `--fail-on` | high | Exit 2 at this severity or above. `none` always exits 0 when the run itself succeeded |

A missing download count skips `PHEME-DOWNLOADS-001` and prints a warning. It does not fail the run. A failed metadata lookup does. The exit code is then 1, even if other findings were printed.

Popular names in [`corpus/popular.yml`](../corpus/popular.yml) are trusted. Pheme still reports one of those names if the registry returns 404. It does not flag it for age, downloads, or as a typo of itself. Names shorter than five characters are trusted and are not used as typo anchors.

Each entry has a tier. `ai` is the default. `general` is a high-traffic PyPI or npm package outside that list. `trusted` is a real library that sits close to an anchor: it is not used as an anchor, and it is not flagged. A near-miss of a general anchor is medium when that package already has history and a download count at or above the threshold. It is high when the name is not registered. It is critical when the name exists and is new, quiet, missing a download count, or an npm security-holding version (the latest version ends in `-security`).

## Near-misses

Comparison uses the registry's own normalization. On PyPI, PEP 503 makes `LangChain_Core` and `langchain-core` the same project, so that pair is not a finding. npm only lowercases the name.

After normalization, a name is a near-miss of an anchor when:

- the letters match and only `-`, `_`, or `.` differ, or
- the Damerau-Levenshtein distance is 1 (an adjacent swap counts as one typo), or
- the distance is 2 and both names are at least 8 characters.

`pheme watch` does not query every string at those distances. Each watched name produces deletions, adjacent swaps, punctuation changes, and one homoglyph substitution (`o`/`0`, `l`/`1`, `i`/`1`). `--feed` is what catches a substitution that is not in that set, and only if the name is in the short public feed at the moment you ask.

## Corpus

[`corpus/slopsquat.yml`](../corpus/slopsquat.yml) is the starter list. Every entry has `name`, `ecosystem` (`pypi` or `npm`), `intended` (the project the sources say was usually meant), a `note`, and at least one `sources` item with a public `url`.

A pull request that adds a name should:

- link a public paper, advisory, or write-up that records the name as a model hallucination
- name the project a reader probably wanted
- say, in the note, that a hit is not a claim about the current publisher
- add a fixture-style case in `tests/` so the id still fires
- leave the curated popular list alone unless the name is a library people actually install on purpose

Do not add a name because it looks suspicious. Do not add a name you registered yourself as a trap.

## Severity

| Situation | Result |
| --- | --- |
| Documented hallucination, and the name exists | `PHEME-SLOP-001` critical |
| Documented hallucination, and the name is not registered | `PHEME-SLOP-001` high, plus `PHEME-MISSING-001` |
| Near-miss that exists, and it is new, quiet, has no download count, or is an npm security-holding version | `PHEME-TYPO-001` critical |
| Near-miss of an AI anchor with history and downloads, or any near-miss that is not registered yet | `PHEME-TYPO-001` high |
| Near-miss of a general anchor that exists and already has history and downloads | `PHEME-TYPO-001` medium |
| Name is simply absent | `PHEME-MISSING-001` high |
| Exists, not trusted, younger than the age threshold | `PHEME-NEW-001` medium |
| Exists, not trusted, downloads below the threshold | `PHEME-DOWNLOADS-001` medium |

One dependency can produce more than one row. A typo that was published two days ago and has twelve downloads is a critical typo plus a medium age row plus a medium downloads row. The gate fails once.

## Watch state

`.pheme/watch-state.json` stores names Pheme has already reported. The next run skips them. Delete the file, or pass `--reset`, to see the current lookalikes again. `--no-state` is the one-shot used by the README demo: report everything, write nothing.
