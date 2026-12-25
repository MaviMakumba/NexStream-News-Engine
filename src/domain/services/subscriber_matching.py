"""Bir haberin bir abonenin tercihleriyle eşleşip eşleşmediğini belirleyen saf
domain mantığı — dış bağımlılık yok (bkz. domain/scoring/ ile aynı felsefe).

Hem anlık keyword alert'te (news_service.py) hem günlük digest
kişiselleştirmesinde (newsletter_job.py) kullanılır — eskiden ikisi de kendi
keyword eşleştirme mantığını ayrı ayrı yazıyordu.
"""

import re
from typing import Dict, FrozenSet, List, Optional
from src.domain.models.article import Article
from src.domain.models.subscriber import Subscriber
from src.domain.services.turkish_morphology import is_inflection_of

# Bilinen "yanlış dost" çakışmaları: "altın" (gold) kökü, "alt" kelimesinin
# "altında"/"altındaki" çekimiyle TAM AYNI harfleri paylaşıyor. İkisinin de önünde gerçek
# bir kelime sınırı var, morfolojik analiz olmadan ayrılamaz; çakışan TAM kelimeler için
# küçük bir istisna listesi tutulur.
_FALSE_FRIEND_WORDS: Dict[str, FrozenSet[str]] = {
    "altın": frozenset({"altında", "altındaki", "altından", "altındayken"}),
}


def _term_occurs_in(term: str, text: str) -> bool:
    """`term` metinde bilinen bir yanlış-dost istisnası OLMADAN en az bir
    yerde geçiyor mu. `term`/`text` çağıran tarafta zaten `_tr_lower` ile
    küçültülmüş olmalı."""
    exclusions = _FALSE_FRIEND_WORDS.get(term, frozenset())
    # Kelimenin tamamını al, sonra kalan parçanın gerçek bir çekim eki dizisi olup
    # olmadığına bak: saf önek eşleşmesi "tren"i "Trendyol"a da eşleştirir.
    for m in re.finditer(r"\b" + re.escape(term) + r"\w*", text):
        word = m.group(0)
        if word in exclusions:
            continue
        if is_inflection_of(term, word):
            return True
    return False


# Arama tarafı (news_service) da aynı yardımcıları kullanır — tek doğruluk kaynağı.
term_occurs_in = _term_occurs_in
FALSE_FRIEND_ROOTS = tuple(_FALSE_FRIEND_WORDS)


def _en_lower(text: str) -> str:
    return text.replace("İ", "i").lower()


def _tr_lower(text: str) -> str:
    """Türkçe uyumlu küçük harfe çevirme. Python'un varsayılan `.lower()`'ı
    "İ" (U+0130) karakterini tek bir "i" değil "i" + birleşen nokta işaretine
    çevirir — bu da örn. kullanıcı "İSTANBUL" yazınca metindeki "istanbul"
    ile hiç eşleşmemesine yol açar. Önce İ/I'yı ASCII karşılıklarına
    sabitleyip öyle küçültmek bu sorunu ortadan kaldırır."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def matched_keyword(article: Article, keywords: List[str]) -> Optional[str]:
    """Başlık/özet/içerikte geçen ilk anahtar kelimeyi döner, yoksa None.

    Eşleşme kelimenin BAŞINDA aranır (`\\bifade`): çekimler ("altının") yakalansın ama
    "altın", "gözaltına"nın ortasında eşleşmesin. Çok kelimeli ifadede ("gram altın")
    kelimeler YAN YANA geçmelidir. `\\b`'nin ayıramadığı "altında" gibi çakışmaları
    `_term_occurs_in`, `_FALSE_FRIEND_WORDS` ile eler."""
    if not keywords:
        return None
    raw = f"{article.title} {article.summary or ''} {article.content[:500]}"
    # Haberler iki dilli: "Israel"in I'sı Türkçe kuralla "ı" olur ve "israel" ile hiç
    # eşleşmezdi. Her kural kendi içinde tutarlı uygulanır (metin ve kelime birlikte).
    texts = [(lower, lower(raw)) for lower in (_tr_lower, _en_lower)]
    for kw in keywords:
        if any(_term_occurs_in(lower(kw), text) for lower, text in texts):
            return kw
    return None


def has_preferences(sub: Subscriber) -> bool:
    """Abone hiç tercih belirtmemiş mi (konu/kaynak/keyword) — belirtmemişse
    kişiselleştirme uygulanmaz, genel akış gönderilir."""
    return bool(sub.keywords or sub.preferred_topics or sub.preferred_sources)


def article_matches_subscriber(article: Article, sub: Subscriber) -> bool:
    """Haber, abonenin konu/kaynak/keyword tercihlerinden en az biriyle eşleşiyor mu (OR)."""
    if sub.preferred_topics and article.topic in sub.preferred_topics:
        return True
    if sub.preferred_sources and article.source in sub.preferred_sources:
        return True
    if matched_keyword(article, sub.keywords) is not None:
        return True
    return False
