"""Two fingerprints that moving code must not change: the words heard.py puts back (read from the rules' code) and
the AI's prompt. A wanted change: run python packaging/make_snapshot.py --heard and explain it in the commit."""
import json
import os
import sys

import pytest

from mingo.understanding import router

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "packaging"))

from make_snapshot import HEARD_OUT, heard_now, sha256  # noqa: E402


def _saved() -> dict:
    with open(HEARD_OUT, encoding="utf-8") as f:
        return json.load(f)


def test_the_ai_prompt_is_unchanged():
    assert sha256(router.LLM_SYSTEM) == _saved()["llm_system_sha256"]


def test_heard_knows_the_same_words():
    version, now = heard_now()
    saved = _saved()["vocab"]
    if version not in saved:
        pytest.skip(f"no snapshot for Python {version}: run packaging/make_snapshot.py --heard with it")
    assert now == saved[version]
