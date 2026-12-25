"""Aramada alaka: anlamsız sorgu boş döner, Türkçe karaktersiz yazım gerçek yazımına çevrilir."""

from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from src.adapters.repositories.news_repository import NewsRepository
from src.application.services.news_service import NewsService
from src.domain.models.article import Article
from src.domain.services.turkish_morphology import restore_turkish_letters, to_ascii
from src.infrastructure.config.database import Base
from src.infrastructure.config.settings import settings


@pytest.fixture
def repo():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _postgres_translate(conn, _):
        conn.create_function("translate", 3, lambda s, a, b: s.translate(str.maketrans(a, b)))

    Base.metadata.create_all(engine)
    repository = NewsRepository(sessionmaker(bind=engine)())
    rows = [
        ("Fenerbahçe'den transfer hamlesi", "Sports", "Positive"),
        ("Fenerbahçe maçı bu akşam", "Sports", "Neutral"),
        ("Seçim takvimi açıklandı", "Politics", "Neutral"),
        ("Gram altın rekor kırdı", "Economy", "Positive"),
        ("Yeni transfer dönemi başlıyor", "Sports", "Neutral"),
        ("Apple unveils a new phone", "Technology", "Neutral"),
    ]
    for i, (title, topic, sentiment) in enumerate(rows):
        repository.save_article(Article(title=title, source="TRT", url=f"https://e.com/{i}", content=title,
                                        summary="", topic=topic, sentiment_label=sentiment, entities={}))
    return repository


def _service(repo, semantic=()):
    NewsService.reset_entity_vocabulary_cache()
    search = MagicMock()
    search.search.return_value = [
        {"id": str(i), "title": t, "summary": "", "source": "TRT", "url": "u", "score": s, "published_at": ""}
        for i, t, s in semantic
    ]
    return NewsService(repository=repo, analyzer=MagicMock(), search_repository=search), search


def _titles(results):
    return [r["title"] for r in results]


def test_query_unknown_to_the_corpus_returns_nothing(repo):
    service, _ = _service(repo, [(1, "alakasız", settings.search_semantic_only_min_score - 0.01)])
    assert service.hybrid_search("asdfgh qwerty") == []


def test_strong_semantic_match_survives_without_a_shared_word(repo):
    """"minimum wage" → "Asgari ücret": ortak kelime yok ama anlam aynı."""
    service, _ = _service(repo, [(3, "Seçim takvimi açıklandı", settings.search_semantic_only_min_score)])
    assert _titles(service.hybrid_search("ballot schedule")) == ["Seçim takvimi açıklandı"]


def test_weak_semantic_neighbours_stay_when_a_word_matches(repo):
    service, _ = _service(repo, [(6, "Apple unveils a new phone", 0.45)])
    titles = _titles(service.hybrid_search("seçim"))
    assert titles[0] == "Seçim takvimi açıklandı"
    assert "Apple unveils a new phone" in titles


@pytest.mark.parametrize("query, expected", [
    ("fenerbahce", "Fenerbahçe"), ("Fenerbahce maci", "Fenerbahçe maçı bu akşam"),
    ("secim", "Seçim takvimi açıklandı"), ("altin", "Gram altın rekor kırdı"),
])
def test_query_typed_without_turkish_letters_finds_the_article(repo, query, expected):
    service, search = _service(repo)
    assert _titles(service.hybrid_search(query))[0].startswith(expected)
    assert not search.search.call_args.args[0].isascii()   # vektör araması da düzeltilmiş yazımla yapılır


def test_letters_are_restored_even_if_another_word_already_matched(repo):
    """"transfer" tek başına eşleşiyor diye "fenerbahce" kaybolmamalı."""
    service, _ = _service(repo)
    assert _titles(service.hybrid_search("fenerbahce transfer"))[0] == "Fenerbahçe'den transfer hamlesi"


def test_ascii_link_in_the_body_does_not_count_as_the_word(repo):
    """Canlıda görüldü: gövdedeki "#asgariucret"/bağlantı yüzünden "ucret" bulunmuş sayılıyordu."""
    for title, content in [("Asgari ücret belli oldu", "x"), ("Mahkeme ilanı", "asgari bilgi, e.com/ucret-ilani")]:
        repo.save_article(Article(title=title, source="TRT", url=title, content=content, summary="", entities={}))
    service, _ = _service(repo)
    assert _titles(service.hybrid_search("asgari ucret")) == _titles(service.hybrid_search("asgari ücret"))
    assert _titles(service.hybrid_search("asgari ucret"))[0] == "Asgari ücret belli oldu"


def test_matching_query_is_left_alone(repo):
    service, search = _service(repo)
    service.repository = MagicMock(wraps=repo)
    service.hybrid_search("apple phone")
    service.repository.search_titles_ignoring_turkish_letters.assert_not_called()
    assert search.search.call_args.args[0] == "apple phone"


def test_restoration_failure_keeps_the_original_query(repo):
    service, search = _service(repo)
    service.repository = MagicMock(wraps=repo)
    service.repository.search_titles_ignoring_turkish_letters.side_effect = RuntimeError("db")
    assert service.hybrid_search("fenerbahce") == []
    assert search.search.call_args.args[0] == "fenerbahce"


def test_results_carry_topic_and_sentiment(repo):
    service, _ = _service(repo)
    top = service.hybrid_search("seçim")[0]
    assert (top["topic"], top["sentiment_label"]) == ("Politics", "Neutral")


def test_restore_picks_the_most_common_spelling_and_ignores_longer_words():
    texts = ["seçim seçimler secim", "seçimi", "secimsel"]
    assert restore_turkish_letters("secim", texts) == "seçim"
    assert restore_turkish_letters("tren", ["trendyol"]) is None
    assert to_ascii("ÇĞİÖŞÜ çğıöşü") == "CGIOSU cgiosu"
