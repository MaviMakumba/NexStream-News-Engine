"""build_analysis_prompt: her alan prompt'ta istenir ve sabit şablon karakter bütçesini
aşmaz (şablon her Groq çağrısında token yakar)."""
from src.adapters.analysis.common import build_analysis_prompt

# Şablonun kendisi (makale metni olmadan) — bu, her Groq çağrısında tekrarlanan
# sabit ek yük. 850 karakter (~212 token) sıkıştırma öncesi ~1113 karakterdi
# (~278 token); yeniden şişmeye karşı regresyon tavanı olarak biraz payla tutuldu.
# 29 Eyl 2026 (S1): 4 yeni konu + 5 kısa ipucu için 850 → 1000.
_TEMPLATE_ONLY_CHAR_BUDGET = 1000


def test_template_only_overhead_stays_under_budget():
    """Makale metninden bağımsız sabit şablon ek yükü bütçeyi aşmamalı."""
    template_only = build_analysis_prompt("")
    assert len(template_only) < _TEMPLATE_ONLY_CHAR_BUDGET


def test_prompt_requests_every_required_field():
    prompt = build_analysis_prompt("Örnek haber metni.")
    for field in ("sentiment_score", "sentiment_label", "summary", "entities", "topic"):
        assert field in prompt


def test_prompt_still_calibrates_sentiment_extremes():
    """Sıkıştırma, uç değer kalibrasyon örneklerini (breakthrough/victory,
    disaster/death/crisis) silmemeli — bunlar modelin skor aralığını
    doğru kullanmasını sağlıyor, sadece madde işaretleri/tekrar kırpıldı."""
    prompt = build_analysis_prompt("")
    assert "breakthrough" in prompt or "victory" in prompt
    assert "disaster" in prompt or "crisis" in prompt


def test_prompt_lists_every_registered_topic_and_hints():
    from src.domain.topics import TOPICS
    prompt = build_analysis_prompt("")
    for t in TOPICS:
        assert t.id in prompt, t.id
        if t.hint:
            assert t.hint in prompt, t.id


def test_prompt_truncates_article_at_1000_chars():
    long_text = "A" * 2000
    prompt = build_analysis_prompt(long_text)
    assert "A" * 1001 not in prompt
    assert "A" * 1000 in prompt
