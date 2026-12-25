"""src/adapters/analysis/groq_question_answerer.py

RAG soru-cevap adapter'ı — kanıt paketinden TEK bir Groq çağrısıyla
yapılandırılmış bir sentez üretir (coverage/answer/used_sources).

GroqAnalyzer'dan bilinçli iki farkı var:
- Sessiz nötr fallback YOK: başarısızlıkta QuestionAnsweringError fırlatılır. Uydurulmuş
  bir cevap, açık bir hatadan kötüdür.
- 429'da BEKLEMEZ, hemen hata döner: kullanıcının HTTP isteği içinde çalışır,
  Retry-After ise dakikalar sürebilir.

Ayrı bir model kullanır: Groq kotası model başınadır, worker'la aynı modelde Soru Sor'a
pay kalmıyordu.
"""

import json
import logging
import time
from datetime import datetime, timezone

import requests

from src.domain.ports.question_answering_port import QuestionAnsweringPort, QuestionAnsweringError
from src.adapters.analysis.rag_common import build_rag_prompt, parse_rag_json
from src.infrastructure.config.settings import settings
from src.adapters.api.metrics import groq_latency_seconds, groq_rate_limit_total, rag_tokens_total

logger = logging.getLogger(__name__)


class GroqQuestionAnswerer(QuestionAnsweringPort):
    def __init__(self):
        self.api_key = settings.groq_api_key
        # Worker'ın modelinden BİLİNÇLİ olarak farklı (bkz. modül docstring'i).
        self.model = "openai/gpt-oss-120b"
        self.api_url = "https://api.groq.com/openai/v1/chat/completions"

    @staticmethod
    def _record_token_usage(usage) -> None:
        """Groq `usage` alanını RAG sayacına yazar; eksik/bozuksa sessizce atlar (metrik cevabı bozmaz)."""
        if not isinstance(usage, dict):
            return
        for kind, field in (("prompt", "prompt_tokens"), ("completion", "completion_tokens")):
            value = usage.get(field)
            if isinstance(value, (int, float)) and value > 0:
                rag_tokens_total.labels(kind=kind).inc(value)

    def answer(self, question: str, sources: list, history: list, corroboration_level: str) -> dict:
        # "Bugün" burada (adapter sınırında) hesaplanır — build_rag_prompt saf/
        # test edilebilir kalır (wall-clock'a bağımlı değil), bkz. rag_common.py.
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        prompt = build_rag_prompt(question, sources, history, corroboration_level, today)
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 800,
            "temperature": 0.2,
            "reasoning_effort": "low",
        }

        for attempt in range(3):
            try:
                start = time.time()
                r = requests.post(self.api_url, headers=headers, json=payload, timeout=30)
                groq_latency_seconds.observe(time.time() - start)

                if r.status_code == 429:
                    groq_rate_limit_total.inc()
                    # Fail-fast: Retry-After'ı BEKLEME, kullanıcı ekranda bekliyor.
                    logger.warning(
                        "Groq rate limit (soru-cevap) — interaktif istek beklemeden başarısız sayılıyor"
                    )
                    raise QuestionAnsweringError("Groq şu an kotasını doldurmuş, birazdan tekrar dene")

                r.raise_for_status()
                body = r.json()
                self._record_token_usage(body.get("usage"))
                content = body["choices"][0]["message"]["content"]
                return parse_rag_json(content)

            except json.JSONDecodeError:
                logger.warning("Groq soru-cevap JSON parse hatası, deneme %d", attempt + 1)
                continue
            except QuestionAnsweringError:
                raise
            except Exception as e:
                logger.error("Groq soru-cevap hatası: %s", e)
                if attempt < 1:
                    time.sleep(2)
                continue

        raise QuestionAnsweringError("Groq: tüm denemeler başarısız (soru-cevap)")
