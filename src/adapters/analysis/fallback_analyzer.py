"""Analyzer fallback zinciri — Chain of Responsibility.

Sıra: Groq (birincil) → HuggingFace (yedek, anahtar varsa) → nötr sonuç.
Zincir kompozisyonu factory.build_analyzer()'dadır; burada sadece mekanizma var.
"""

import logging
from typing import Callable, List, Optional, TypeVar
from src.domain.ports.analysis_port import AnalysisPort, AnalysisError, neutral_analysis
from src.adapters.api.metrics import analysis_fallback_total

logger = logging.getLogger(__name__)

T = TypeVar("T")


class FallbackAnalyzer(AnalysisPort):
    """Birden çok analyzer'ı sırayla dener; ilk başarılıyı döner.

    Hepsi başarısızsa analyze_text nötr fallback döner (servis hot-path'i asla çökmez).
    """

    def __init__(self, analyzers: List[AnalysisPort]):
        if not analyzers:
            raise ValueError("FallbackAnalyzer en az bir analyzer gerektirir")
        self.analyzers = analyzers

    def analyze_text(self, text: str) -> dict:
        try:
            return self.analyze_or_raise(text)
        except AnalysisError:
            logger.error("Tüm analyzer'lar başarısız, nötr fallback dönülüyor.")
            analysis_fallback_total.inc()
            return neutral_analysis(text)

    def analyze_or_raise(self, text: str) -> dict:
        return self._first_success(lambda analyzer: analyzer.analyze_or_raise(text))

    def analyze_batch_or_raise(self, texts: List[str]) -> List[Optional[dict]]:
        return self._first_success(lambda analyzer: analyzer.analyze_batch_or_raise(texts))

    def _first_success(self, call: Callable[[AnalysisPort], T]) -> T:
        for analyzer in self.analyzers:
            try:
                return call(analyzer)
            except AnalysisError as e:
                logger.warning("%s başarısız, sıradaki analyzer'a geçiliyor: %s",
                               type(analyzer).__name__, e)
        raise AnalysisError("Tüm analyzer'lar başarısız")
