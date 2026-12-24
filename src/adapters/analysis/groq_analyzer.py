"""Groq LLM adapter'ı — birincil analyzer (openai/gpt-oss-20b, v2.1.1'de değişti).

Tek prompt'ta sentiment + entities + topic + summary üretir (maliyet: 1 istek/haber).
Rate limit (429) yanıtında Retry-After header'ına uyar; 5 deneme sonrası
AnalysisError fırlatır (FallbackAnalyzer yedeğe geçsin diye).

v2.1.1 (18 Ağu 2026): `llama-3.1-8b-instant` Groq'un model listesinden tamamen
kaldırılmış (`model_not_found`, HTTP 404) — canlıda 17 Ağustos ~08:35 UTC'den
beri her haber sessizce nötr fallback'e düşüyordu (bkz. CLAUDE.md). Yerine
`openai/gpt-oss-20b` geçti: Groq'taki reasoning modelleri `content`'i
`reasoning`'den AYRI bir alanda döner (qwen3.6 gibi `<think>` etiketini content
içine gömen modellerin aksine), bu yüzden JSON parse'ı bozmuyor.
`reasoning_effort="low"` reasoning token bütçesini küçük tutuyor (~50 token);
`max_tokens` bu yüzden 350'den 600'e çıkarıldı (reasoning + JSON çıktısı için).

31 Ağu 2026: `openai/gpt-oss-20b`'nin RPM=30 limiti VAR ama asıl darboğaz
TPM=8000 (token/dakika) — çağıran taraftaki sabit 2sn throttle SADECE RPM'i
hedefliyordu, TPM'i hiç hesaba katmıyordu (2sn ile dakikada 30 istek deneniyor,
istek başına ~700-1000 token ile bu ~25-30K token/dk demek, TPM tavanının
~3 katı). Sonuç: bir kaynağın birikmiş haberlerinde ilk birkaç istekte hemen
429'a çarpılıyor, Groq dakikalarca bekleme dayatıyor, pipeline saatlerce geri
düşüyor. Sabit bir "daha uzun bekle" tahmini yerine Groq'un HER yanıtta
döndürdüğü `x-ratelimit-remaining-tokens`/`x-ratelimit-reset-tokens`
header'ları okunuyor — kalan bütçe güvenlik payının altına düşünce, 429
gelmesini BEKLEMEDEN, Groq'un kendi bildirdiği süre kadar proaktif bekleniyor
(bkz. `_throttle_for_remaining_budget`). Kendi kendini kalibre eder, prompt
uzunluğu/model davranışı değişse de sabit bir sayıya bağlı kalmaz.

31 Ağu 2026 (roadmap #25, TPD maliyeti düşürme, 1. adım): şablon prompt'u
(`common.py::build_analysis_prompt`) sıkıştırıldı VE Groq yanıtındaki gerçek
`usage.prompt_tokens`/`completion_tokens` artık `nexstream_groq_tokens_total`
metriğine işleniyor (bkz. `_record_token_usage`) — TPD kısıtı bundan sonra
tahmine değil Grafana'daki gerçek veriye dayanabilir. Near-duplicate haberlerin
`is_near_duplicate` kontrolünden ÖNCE (news_service.py) tam Groq analizi
alması bilinçli olarak bugün kapsam dışı bırakıldı — `is_duplicate` şu an
feed'den filtrelenmiyor, analizi atlamak görünür bir kalite regresyonu
(boş/nötr kart) demek, ayrı bir ürün kararı gerektiriyor.
"""

import json
import logging
import re
import time
from typing import Callable, List, Optional, TypeVar
from src.domain.ports.analysis_port import AnalysisPort, AnalysisError, neutral_analysis
from src.adapters.analysis.common import (
    build_analysis_prompt, build_batch_prompt, new_article_ids, parse_analysis_json, parse_batch_json,
)
from src.infrastructure.config.settings import settings
from src.adapters.api.metrics import groq_latency_seconds, groq_rate_limit_total, groq_tokens_total

logger = logging.getLogger(__name__)

T = TypeVar("T")

_MAX_TOKENS_SINGLE = 600
# Toplu istek: ortak akıl yürütme payı + haber başına JSON çıktısı.
_MAX_TOKENS_REASONING = 500
_MAX_TOKENS_PER_ARTICLE = 250

_DURATION_RE = re.compile(r"(?:(\d+)m)?([\d.]+)s")
# 429 gövdesi: "... on tokens per day (TPD): Limit 200000, Used ..."
_LIMIT_KIND_RE = re.compile(r"\((TPD|TPM|RPD|RPM|ASH|ASD)\)")


class GroqRateLimited(AnalysisError):
    """Havuz modunda (wait_on_rate_limit=False) 429 alındığında fırlatılır —
    PooledGroqAnalyzer modeli retry_after kadar soğumaya alıp diğerine geçer."""

    def __init__(self, retry_after: float, kind: str = "?"):
        super().__init__(f"Groq rate limit ({kind}), retry_after={retry_after}s")
        self.retry_after = retry_after
        self.kind = kind


class GroqAnalyzer(AnalysisPort):
    # Bu eşiğin altına düşen kalan TPM bütçesi, bir sonraki isteğin (prompt +
    # completion, gözlemlenen ortalama ~700-1000 token) 429'a çarpma riskini
    # taşıdığı anlamına gelir — güvenlik payı olarak biraz yüksek tutuldu.
    _TOKEN_SAFETY_MARGIN = 1000

    def __init__(
        self,
        model: str = "openai/gpt-oss-20b",
        wait_on_rate_limit: bool = True,
        on_usage: Callable[[int], None] | None = None,
    ):
        self.api_key = settings.groq_api_key
        self.model = model
        # Başarılı her yanıtın gerçek token tüketimini (prompt+completion)
        # dinleyene bildirir — havuzun taşma bütçesi buradan beslenir.
        self._on_usage = on_usage
        # False: 429'da uyumak yerine GroqRateLimited fırlat (havuz kendisi
        # başka modele geçer / bekler). True: tek-model eski davranış.
        self.wait_on_rate_limit = wait_on_rate_limit
        self.api_url = "https://api.groq.com/openai/v1/chat/completions"

    @staticmethod
    def _rate_limit_kind(response) -> str:
        """429 gövdesinden hangi kovanın dolduğunu (TPD/TPM/RPD/RPM) çıkarır."""
        try:
            message = response.json()["error"]["message"]
        except Exception:
            return "?"
        match = _LIMIT_KIND_RE.search(message) if isinstance(message, str) else None
        return match.group(1) if match else "?"

    @staticmethod
    def _parse_duration(value: str) -> float:
        """Groq'un 'x-ratelimit-reset-*' header'larındaki '2m59.56s' / '7.66s'
        formatını saniyeye çevirir. Tanınmayan/boş girdide 0.0 döner (çökmez)."""
        if not value:
            return 0.0
        match = _DURATION_RE.match(value.strip())
        if not match:
            return 0.0
        minutes = float(match.group(1) or 0)
        seconds = float(match.group(2) or 0)
        return minutes * 60 + seconds

    def _throttle_for_remaining_budget(self, headers) -> None:
        """TPM tavanına yaklaşıldıysa, 429 gelmesini BEKLEMEDEN Groq'un kendi
        bildirdiği süre kadar proaktif bekler. Header eksik/parse edilemezse
        VEYA `headers` gerçek bir dict-benzeri değilse (ör. test mock'u —
        `MagicMock().get(...)` string değil başka bir MagicMock döndürür,
        `int()`/`.strip()` sessizce "başarılı" görünüp yanlış değer üretebilir)
        sessizce atlanır — mevcut reaktif 429 akışı zaten bir güvenlik ağı."""
        remaining_raw = headers.get("x-ratelimit-remaining-tokens")
        if not isinstance(remaining_raw, str):
            return
        try:
            remaining = int(remaining_raw)
        except ValueError:
            return
        # Lazy import — dosya başına taşınırsa groq_pool.py'nin bu dosyayı
        # import etmesiyle dairesel import oluşur (bkz. groq_pool.py).
        from src.adapters.analysis.groq_pool import record_remaining
        record_remaining(self.model, remaining)
        if remaining >= self._TOKEN_SAFETY_MARGIN:
            return
        reset_raw = headers.get("x-ratelimit-reset-tokens")
        wait = self._parse_duration(reset_raw) if isinstance(reset_raw, str) else 0.0
        if wait > 0:
            logger.info(
                "Groq TPM tavanına yakın (%d token kaldı), %.2fs proaktif bekleniyor...",
                remaining, wait,
            )
            time.sleep(wait)

    def _record_token_usage(self, usage) -> None:
        """Groq'un OpenAI-uyumlu `usage` alanını nexstream_groq_tokens_total'a
        işler — TPD maliyetinin artık tahmine değil gerçek veriye dayanmasını
        sağlar (bkz. CLAUDE.md roadmap #25). `usage` eksik/dict-değilse (farklı
        bir API sürümü, test mock'u) sessizce atlanır, analiz sonucunu etkilemez."""
        if not isinstance(usage, dict):
            return
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        if isinstance(prompt_tokens, int):
            groq_tokens_total.labels(model=self.model, kind="prompt").inc(prompt_tokens)
        if isinstance(completion_tokens, int):
            groq_tokens_total.labels(model=self.model, kind="completion").inc(completion_tokens)
        if self._on_usage and isinstance(prompt_tokens, int) and isinstance(completion_tokens, int):
            self._on_usage(prompt_tokens + completion_tokens)

    def analyze_text(self, text: str) -> dict:
        try:
            return self.analyze_or_raise(text)
        except AnalysisError:
            return neutral_analysis(text)

    def analyze_or_raise(self, text: str) -> dict:
        return self._complete(
            build_analysis_prompt(text), _MAX_TOKENS_SINGLE,
            lambda content: parse_analysis_json(content, text),
        )

    def analyze_batch_or_raise(self, texts: List[str]) -> List[Optional[dict]]:
        if not texts:
            return []
        ids = new_article_ids(len(texts))
        return self._complete(
            build_batch_prompt(texts, ids), _MAX_TOKENS_REASONING + _MAX_TOKENS_PER_ARTICLE * len(texts),
            lambda content: parse_batch_json(content, texts, ids),
            on_unparseable=lambda: [None] * len(texts),
        )

    def _complete(self, prompt: str, max_tokens: int, parse: Callable[[str], T],
                  on_unparseable: Callable[[], T] | None = None) -> T:
        """Tek Groq isteği + 429/parse yeniden denemeleri; yanıtı `parse` çözer.

        `on_unparseable`: verilirse bozuk JSON'da istek TEKRARLANMAZ, bu değer döner
        (toplu analizde yeniden deneme kararı ve sayacı çağırandadır)."""
        import requests

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.1,
            "reasoning_effort": "low",
        }

        for attempt in range(5):
            try:
                start = time.time()
                r = requests.post(self.api_url, headers=headers, json=payload, timeout=60)
                groq_latency_seconds.observe(time.time() - start)

                if r.status_code == 429:
                    groq_rate_limit_total.inc()
                    wait = int(r.headers.get("retry-after", 5))
                    kind = self._rate_limit_kind(r)
                    if not self.wait_on_rate_limit:
                        logger.warning("Groq rate limit (%s, %s), model %ds soğumaya alınıyor", self.model, kind, wait)
                        raise GroqRateLimited(wait, kind)
                    logger.warning("Groq rate limit (%s, %s), %ds bekleniyor...", self.model, kind, wait)
                    time.sleep(wait)
                    continue

                r.raise_for_status()
                self._throttle_for_remaining_budget(r.headers)
                data = r.json()
                self._record_token_usage(data.get("usage"))
                return parse(data["choices"][0]["message"]["content"])

            except json.JSONDecodeError:
                if on_unparseable:
                    logger.warning("Groq toplu yanıtı çözülemedi (%s)", self.model)
                    return on_unparseable()
                logger.warning("Groq JSON parse hatası, deneme %d", attempt + 1)
                continue
            except GroqRateLimited:
                raise
            except Exception as e:
                logger.error("Groq analiz hatası: %s", e)
                if attempt < 2:
                    time.sleep(5)
                continue

        raise AnalysisError("Groq: tüm denemeler başarısız")
