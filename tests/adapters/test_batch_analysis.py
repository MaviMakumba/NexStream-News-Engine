"""Tek istekte çok haber: sonuçlar doğru habere gitmeli, kota sınırları tutmalı."""
import json
from unittest.mock import MagicMock, patch

import pytest

from src.adapters.analysis.common import build_batch_prompt, parse_batch_json
from src.adapters.analysis.fallback_analyzer import FallbackAnalyzer
from src.adapters.analysis.groq_analyzer import GroqAnalyzer, GroqRateLimited
from src.adapters.analysis.groq_pool import PooledGroqAnalyzer
from src.adapters.analysis.token_budget import RollingBudget
from src.adapters.analysis import groq_pool
from src.domain.ports.analysis_port import AnalysisError, AnalysisPort
from src.infrastructure.config.settings import settings


def _item(i, summary, **kw):
    return {"id": i, "sentiment_score": 0.5, "summary": summary, "topic": "Sports", "entities": {}, **kw}


def _payload(*items):
    return json.dumps({"results": list(items)})


def test_results_are_matched_by_id_not_position():
    out = parse_batch_json(_payload(_item(3, "c"), _item(1, "a")), ["x", "y", "z"])
    assert [r and r["summary"] for r in out] == ["a", None, "c"]


@pytest.mark.parametrize("bad", [
    {"id": 9}, {"id": 0}, {"id": -1}, {"no": "id"}, "text", None, _item(1, "s", sentiment_score="high"),
])
def test_malformed_items_do_not_break_the_others(bad):
    out = parse_batch_json(_payload(bad, _item(2, "ok")), ["x", "y"])
    assert out[0] is None and out[1]["summary"] == "ok"


def test_duplicate_id_keeps_the_first():
    assert parse_batch_json(_payload(_item(1, "a"), _item(1, "b")), ["x"])[0]["summary"] == "a"


def test_prompt_numbers_and_truncates_articles():
    prompt = build_batch_prompt(["A" * 5000, "ikinci"])
    assert "[1]\n" + "A" * 1000 + "\n\n[2]\nikinci" in prompt


def _response(content):
    r = MagicMock(status_code=200, headers={})
    r.json.return_value = {"choices": [{"message": {"content": content}}],
                           "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    return r


def test_groq_sends_one_request_per_batch():
    with patch("requests.post", return_value=_response(_payload(_item(1, "a"), _item(2, "b")))) as post:
        out = GroqAnalyzer().analyze_batch_or_raise(["x", "y"])
    assert [r["summary"] for r in out] == ["a", "b"]
    post.assert_called_once()


def test_full_batch_fits_the_per_minute_token_limit():
    """Groq max_tokens'ı da 8000 TPM'e sayar; ~3 karakter/token kötümser tahmin."""
    with patch("requests.post", return_value=_response(_payload())) as post:
        GroqAnalyzer().analyze_batch_or_raise(["ş" * 1000] * settings.analysis_batch_size)
    body = post.call_args.kwargs["json"]
    assert len(body["messages"][0]["content"]) / 3 + body["max_tokens"] < 8000


def test_pool_moves_the_batch_to_the_next_model_on_rate_limit():
    groq_pool._cooldown_until.clear()
    pool = PooledGroqAnalyzer(["a", "b"], sleep=lambda s: None)
    pool._analyzers = {
        "a": MagicMock(analyze_batch_or_raise=MagicMock(side_effect=GroqRateLimited(864, "RPD"))),
        "b": MagicMock(analyze_batch_or_raise=MagicMock(return_value=["ok"])),
    }
    try:
        assert pool.analyze_batch_or_raise(["x"]) == ["ok"]
    finally:
        groq_pool._cooldown_until.clear()


def test_overflow_model_closes_after_its_request_share():
    """120b'nin 100 istek/gün kotası Soru Sor ile ortak; worker payını aşmamalı."""
    pool = PooledGroqAnalyzer(["a"], overflow_models=["big"], overflow_request_budget=RollingBudget(2))
    pool._record_overflow_usage(10)
    assert pool._usable_tiers() == [["a"], ["big"]]
    pool._record_overflow_usage(10)
    assert pool._usable_tiers() == [["a"], []]


def test_fallback_chain_passes_the_batch_on():
    first = MagicMock(analyze_batch_or_raise=MagicMock(side_effect=AnalysisError("x")))
    second = MagicMock(analyze_batch_or_raise=MagicMock(return_value=["ok"]))
    assert FallbackAnalyzer([first, second]).analyze_batch_or_raise(["t"]) == ["ok"]


class _OneByOne(AnalysisPort):
    def analyze_text(self, text):
        if text == "bad":
            raise AnalysisError(text)
        return {"summary": text}


def test_default_batch_runs_one_by_one_and_reports_total_failure():
    assert _OneByOne().analyze_batch_or_raise(["a", "bad"]) == [{"summary": "a"}, None]
    with pytest.raises(AnalysisError):
        _OneByOne().analyze_batch_or_raise(["bad"])
