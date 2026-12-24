"""LLM analiz port'u — sentiment + NER + topic çıkarımı sözleşmesi.

Somut implementasyonlar: GroqAnalyzer (birincil), HuggingFaceAnalyzer (yedek),
FallbackAnalyzer (zincir). `analyze_text` asla fırlatmaz; `analyze_or_raise`
fallback zincirinin "bu analyzer başarısız, sıradakine geç" sinyalidir.
"""

from abc import ABC, abstractmethod
from typing import List, Optional


class AnalysisError(Exception):
    """Bir analyzer analizi tamamlayamadığında fırlatılır (fallback zinciri için sinyal)."""


def neutral_analysis(text: str) -> dict:
    """Analiz yapılamadığında kullanılan nötr sonuç (sözleşmenin tüm alanlarıyla)."""
    return {
        "sentiment_score": 0.0,
        "sentiment_label": "Neutral",
        "summary": text[:100],
        "entities": {"persons": [], "organizations": [], "locations": []},
        "topic": "Other",
    }


class AnalysisPort(ABC):
    """Yapay Zeka analizi için sözleşme. Yarın TextBlob gider, Gemini gelir, kod değişmez."""

    @abstractmethod
    def analyze_text(self, text: str) -> dict:
        """
        Dönüş formatı garanti edilmelidir:
        {'sentiment_score': float, 'sentiment_label': str, 'summary': str,
         'entities': dict, 'topic': str}
        Başarısızlıkta exception fırlatmaz — nötr fallback döner.
        """
        pass

    def analyze_or_raise(self, text: str) -> dict:
        """analyze_text'in fallback zincirinde kullanılan, başarısızlıkta AnalysisError
        fırlatan sürümü. Varsayılan güvenli sürüme delege eder; resilient analyzer'lar override eder."""
        return self.analyze_text(text)

    def analyze_batch_or_raise(self, texts: List[str]) -> List[Optional[dict]]:
        """Birden çok metni analiz eder; sonuçlar girdiyle AYNI sıradadır.

        `None` = yalnız o metin analiz edilemedi (çağıran sonra yeniden dener).
        Sağlayıcıya hiç ulaşılamıyorsa AnalysisError fırlatır. Varsayılan sürüm
        tek tek çağırır; istek kotası dar sağlayıcılar tek istekte birleştirir."""
        results: List[Optional[dict]] = []
        for text in texts:
            try:
                results.append(self.analyze_or_raise(text))
            except AnalysisError:
                results.append(None)
        if texts and all(r is None for r in results):
            raise AnalysisError("Toplu analiz: hiçbir metin analiz edilemedi")
        return results
