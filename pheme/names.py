"""Name normalization and near-miss comparison.

PyPI treats `A_B`, `a-b`, and `a.b` as one project (PEP 503). npm does not.
A near-miss is punctuation-only, one edit, or two edits when both names are
at least 8 characters. Edits use Damerau-Levenshtein, so an adjacent swap
counts as one typo. Names shorter than 5 characters are never typo anchors:
`ai` would otherwise match half the registry.
"""

from __future__ import annotations

import re

MIN_ANCHOR_LENGTH = 5

_SEPARATORS = re.compile(r"[-_.]+")
_HOMOGLYPHS = {"o": "0", "0": "o", "l": "1", "1": "l", "i": "1"}


def normalize(name: str, ecosystem: str) -> str:
    text = name.strip()
    if ecosystem == "pypi":
        return _SEPARATORS.sub("-", text.lower()).strip("-")
    if ecosystem == "npm":
        if text.startswith("@"):
            scope, slash, rest = text[1:].partition("/")
            if slash:
                return f"@{scope.lower()}/{rest.lower()}"
        return text.lower()
    raise ValueError(f"unknown ecosystem {ecosystem!r}")


def letters_only(name: str) -> str:
    return re.sub(r"[-_.]", "", name)


def damerau_levenshtein(left: str, right: str) -> int:
    """Restricted Damerau-Levenshtein distance. Adjacent swaps cost 1."""
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous_previous: list[int] | None = None
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, start=1):
        current = [i]
        for j, right_char in enumerate(right, start=1):
            cost = 0 if left_char == right_char else 1
            value = min(
                current[j - 1] + 1,
                previous[j] + 1,
                previous[j - 1] + cost,
            )
            if (
                previous_previous is not None
                and i > 1
                and j > 1
                and left_char == right[j - 2]
                and left[i - 2] == right_char
            ):
                value = min(value, previous_previous[j - 2] + 1)
            current.append(value)
        previous_previous = previous
        previous = current
    return previous[-1]


def describe_near_miss(name: str, anchor: str) -> str | None:
    """Say how `name` resembles `anchor`, or None when it does not.

    Both strings must already be normalized for the same ecosystem.
    """
    if not name or not anchor or name == anchor:
        return None
    if len(anchor) < MIN_ANCHOR_LENGTH:
        return None
    if letters_only(name) == letters_only(anchor):
        return f"the same letters as {anchor} with different punctuation"
    distance = damerau_levenshtein(name, anchor)
    if distance == 1:
        return f"1 edit from {anchor}"
    if distance == 2 and min(len(name), len(anchor)) >= 8:
        return f"2 edits from {anchor}"
    return None


def closest_anchor(name: str, anchors: list[str]) -> tuple[str, str] | None:
    """Return the closest anchor and a phrase, if any anchor is a near-miss."""
    best: tuple[tuple[int, int, str], str, str] | None = None
    for anchor in anchors:
        phrase = describe_near_miss(name, anchor)
        if phrase is None:
            continue
        if phrase.startswith("the same letters"):
            distance = 0
        else:
            distance = damerau_levenshtein(name, anchor)
        key = (distance, len(anchor), anchor)
        if best is None or key < best[0]:
            best = (key, anchor, phrase)
    if best is None:
        return None
    return best[1], best[2]


def lookalike_candidates(name: str, ecosystem: str) -> list[str]:
    """High-value lookalikes only. No full-alphabet substitutions.

    The set is deletions, adjacent swaps, punctuation changes, and a single
    homoglyph swap (o/0, l/1, i/1). Callers cap how many of these are queried.
    """
    normalized = normalize(name, ecosystem)
    if len(normalized) < 3:
        return []
    seen: set[str] = set()
    ordered: list[str] = []

    def add(value: str) -> None:
        candidate = normalize(value, ecosystem)
        if not candidate or candidate == normalized or len(candidate) < 3:
            return
        if candidate in seen:
            return
        seen.add(candidate)
        ordered.append(candidate)

    if any(mark in normalized for mark in "-_."):
        add(normalized.replace("-", "_"))
        add(normalized.replace("_", "-"))
        add(normalized.replace("-", ""))
        add(normalized.replace("_", ""))
        add(re.sub(r"[-_.]", "", normalized))

    chars = list(normalized)
    # Swaps and deletions stay inside the name, not the leading @ of a scope.
    start = 1 if normalized.startswith("@") else 0
    for index in range(start, len(chars) - 1):
        if chars[index] == "/" or chars[index + 1] == "/":
            continue
        if chars[index] == chars[index + 1]:
            continue
        swapped = chars.copy()
        swapped[index], swapped[index + 1] = swapped[index + 1], swapped[index]
        add("".join(swapped))
    for index in range(start, len(chars)):
        if chars[index] in {"/", "@"}:
            continue
        add("".join(chars[:index] + chars[index + 1 :]))
    for index in range(start, len(chars)):
        replacement = _HOMOGLYPHS.get(chars[index])
        if replacement is None:
            continue
        add("".join(chars[:index] + [replacement] + chars[index + 1 :]))
    return ordered
