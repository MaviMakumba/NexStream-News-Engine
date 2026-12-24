"""Groq ana analiz pipeline'ı için havuz bölme — TPM darboğazını iki bağımsız
model kovasına dağıtır (spec: docs/superpowers/specs/2026-09-10-groq-darbogazi-design.md).

10 Eylül 2026'da canlıda ölçüldü: openai/gpt-oss-20b TEK BAŞINA 17 kaynağın
trafiğini karşılayamıyordu (TPM=8000, tek bir istek 184s'lik proaktif
beklemeye takıldı). qwen/qwen3.8-27b AYRI bir 8000 TPM kovasına sahip
(gerçek Groq header'larıyla doğrulandı) ve gpt-oss ailesi gibi content/
reasoning ayrımı temiz (qwen3.6-27b'nin aksine - o <think> etiketini content
içine gömüyor, KULLANILMADI).

Kaynak->model statik ataması YOK: her çağrıda hangi modelin bütçesi daha
rahatsa oraya gidilir (GroqAnalyzer'ın zaten okuduğu x-ratelimit-remaining-
tokens header'ının doğal bir uzantısı). Yeni bir kaynak eklenince hiçbir ek
karar/config gerekmez.
"""

import logging
import threading
import time
from typing import Callable, List, Optional, TypeVar
from src.domain.ports.analysis_port import AnalysisPort, AnalysisError, neutral_analysis
from src.adapters.analysis.groq_analyzer import GroqAnalyzer, GroqRateLimited
from src.adapters.analysis.token_budget import RollingBudget

logger = logging.getLogger(__name__)

T = TypeVar("T")

_FAILED_MODEL_COOLDOWN_SECONDS = 900

_budget_lock = threading.Lock()
_remaining_tokens: dict[str, int] = {}  # model adı -> son bilinen kalan TPM
_cooldown_until: dict[str, float] = {}  # model adı -> 429 sonrası tekrar denenebileceği an (monotonic)


def record_remaining(model: str, remaining: int) -> None:
    """GroqAnalyzer her Groq yanıtından sonra bu modelin kalan TPM bütçesini
    buraya yazar (thread-safe - worker çağrıları run_in_executor thread
    pool'unda çalışıyor)."""
    with _budget_lock:
        _remaining_tokens[model] = remaining


def pick_least_loaded(models: list[str]) -> str:
    """Hiç çağrılmamış model tam bütçeli (sonsuz) sayılır - önce o denenir."""
    with _budget_lock:
        return max(models, key=lambda m: _remaining_tokens.get(m, float("inf")))


class PooledGroqAnalyzer(AnalysisPort):
    """Her çağrıda soğumada OLMAYAN modeller arasından en rahatını seçer.

    28 Eyl 2026: seçim sadece TPM'e bakıyordu, bağlayıcı limit ise günlük
    token kovası (TPD) çıktı — 20b 429 alınca aynı modelde ~200 sn uyunuyor,
    qwen'in kotası boş kalıyordu (24 saatte 248K'ya 1.3K token). Artık 429
    alan model Retry-After kadar soğumaya alınır ve istek hemen diğer modele
    gider; sadece HEPSİ soğumadaysa en erken açılacak olan beklenir.

    7 Eki 2026: iki birincil model akşamları günlük kotada (TPD) birlikte
    tükeniyordu (24 saatte ~437K token, kapasite ~400K) ve haberlerin ~%13'ü
    nötr-fallback'e düşüyordu. `overflow_models` ayrı bir TPD havuzu açan ama
    başka tüketicilerle (RAG/sorgu genişletme) paylaşılan modelleri taşır:
    yalnız birincillerin HEPSİ soğumadayken kullanılır, böylece interaktif
    özellikler bu kotayı gereksiz yere yememiş olur.
    """

    # Tüm modellerin sürekli 429 döndüğü patolojik durumda sonsuz döngüye
    # girmemek için üst sınır (model başına birkaç tur).
    _MAX_ATTEMPTS_PER_MODEL = 3

    def __init__(
        self,
        models: list[str],
        overflow_models: list[str] | None = None,
        overflow_budget: RollingBudget | None = None,
        overflow_request_budget: RollingBudget | None = None,
        clock=time.monotonic,
        sleep=time.sleep,
    ):
        self._primary = list(models)
        self._overflow = list(overflow_models or [])
        # Bütçe, taşma modelinin RAG gibi başka tüketicilerle paylaşılan kotasında
        # worker'ın payını sınırlar; dolunca model devre dışı kalır.
        self._overflow_budget = overflow_budget
        self._overflow_request_budget = overflow_request_budget
        self._analyzers: dict[str, GroqAnalyzer] = {
            m: GroqAnalyzer(
                model=m,
                wait_on_rate_limit=False,
                on_usage=self._record_overflow_usage if m in self._overflow else None,
            )
            for m in self._primary + self._overflow
        }
        self._clock = clock
        self._sleep = sleep

    def _record_overflow_usage(self, tokens: int) -> None:
        if self._overflow_budget:
            self._overflow_budget.record(tokens)
        if self._overflow_request_budget:
            self._overflow_request_budget.record(1)

    def analyze_text(self, text: str) -> dict:
        try:
            return self.analyze_or_raise(text)
        except AnalysisError:
            return neutral_analysis(text)

    def _usable_tiers(self) -> list[list[str]]:
        """Birincil katman, ardından bütçeleri dolmamışsa taşma katmanı."""
        budgets = (self._overflow_budget, self._overflow_request_budget)
        overflow_open = all(b is None or b.has_room() for b in budgets)
        return [self._primary, self._overflow if overflow_open else []]

    def _available_in_first_open_tier(self, now: float) -> list[str]:
        """Birincillerden soğumada olmayanlar; hiçbiri yoksa taşma katmanından.
        `_budget_lock` altında çağrılmalı."""
        for tier in self._usable_tiers():
            available = [m for m in tier if _cooldown_until.get(m, 0) <= now]
            if available:
                return available
        return []

    def analyze_or_raise(self, text: str) -> dict:
        return self._with_available_model(lambda analyzer: analyzer.analyze_or_raise(text))

    def analyze_batch_or_raise(self, texts: List[str]) -> List[Optional[dict]]:
        return self._with_available_model(lambda analyzer: analyzer.analyze_batch_or_raise(texts))

    def _with_available_model(self, call: Callable[[GroqAnalyzer], T]) -> T:
        """`call`ı soğumada olmayan en rahat modelle çalıştırır; 429'da sıradakine geçer."""
        models = list(self._analyzers)
        failed: set[str] = set()
        for _ in range(len(models) * self._MAX_ATTEMPTS_PER_MODEL):
            now = self._clock()
            with _budget_lock:
                available = self._available_in_first_open_tier(now)
                # Bütçesi dolu (kullanılamaz) taşma modeli beklenecek aday sayılmaz.
                waitable = [m for tier in self._usable_tiers() for m in tier]
                earliest = min((_cooldown_until.get(m, 0) for m in waitable), default=now)
            if not available:
                wait = max(0.0, earliest - now)
                logger.warning("Havuzdaki tüm Groq modelleri soğumada, %.0fs bekleniyor...", wait)
                self._sleep(wait)
                continue
            model = pick_least_loaded(available)
            try:
                return call(self._analyzers[model])
            except GroqRateLimited as e:
                with _budget_lock:
                    _cooldown_until[model] = self._clock() + e.retry_after
            except AnalysisError as e:
                # Kaldırılmış model (404) / kalıcı 5xx: dinlendir, diğer modele geç.
                logger.error("Groq modeli %s kullanılamıyor, sıradakine geçiliyor: %s", model, e)
                failed.add(model)
                if failed >= set(models):
                    raise
                with _budget_lock:
                    _cooldown_until[model] = self._clock() + _FAILED_MODEL_COOLDOWN_SECONDS
        raise AnalysisError("Groq havuzu: tüm modeller rate limit'te, deneme sınırı aşıldı")
