"""Near-miss rules and the bounded lookalike generator."""

from pheme.names import (
    closest_anchor,
    damerau_levenshtein,
    describe_near_miss,
    lookalike_candidates,
    normalize,
)


def test_pypi_normalization_collapses_separators():
    assert normalize("LangChain_Core", "pypi") == "langchain-core"
    assert normalize("@LangChain/Core", "npm") == "@langchain/core"


def test_adjacent_swap_is_one_edit():
    assert damerau_levenshtein("langchain", "langchian") == 1
    assert damerau_levenshtein("openai", "openi") == 1
    assert describe_near_miss("langchaib", "langchain") == "1 edit from langchain"


def test_two_edits_need_a_long_name_and_short_anchors_are_ignored():
    assert describe_near_miss("abXYefgh", "abcdefgh") == "2 edits from abcdefgh"
    assert describe_near_miss("abcd", "abXd") is None
    assert describe_near_miss("aio", "ai") is None


def test_punctuation_only_difference():
    assert describe_near_miss("lang-chain", "langchain") == (
        "the same letters as langchain with different punctuation"
    )
    assert describe_near_miss("langchain", "langchain") is None


def test_same_pypi_project_is_not_a_near_miss():
    assert normalize("Lang_Chain", "pypi") == normalize("lang-chain", "pypi")


def test_generator_includes_deletions_and_swaps_not_full_alphabet():
    candidates = lookalike_candidates("openai", "pypi")
    assert "openi" in candidates
    assert "0penai" in candidates
    assert "xopenai" not in candidates
    assert "langchian" in lookalike_candidates("langchain", "pypi")


def test_closest_anchor_picks_the_nearest_popular_name():
    anchor, phrase = closest_anchor("openi", ["openai", "ollama", "transformers"])
    assert anchor == "openai"
    assert phrase == "1 edit from openai"
