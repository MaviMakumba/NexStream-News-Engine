"""Prometheus custom metrikleri — /metrics endpoint'inde dışa verilir.

İsimlendirme: nexstream_<konu>_<birim>. Yeni metrik eklerken burada tanımla,
kullanan modüle import et (tek doğruluk noktası).
"""

from prometheus_client import Counter, Gauge, Histogram

articles_processed_total = Counter(
    "nexstream_articles_processed_total",
    "Total articles processed by the pipeline",
    ["source", "status"],
)

# Konu dengesi izleme (S2): hangi kaynak hangi konuda kaç haber getiriyor. Mevcut
# sayacın etiket kümesi değiştirilmedi (Grafana panelleri/testler bozulmasın).
articles_by_topic_total = Counter(
    "nexstream_articles_by_topic_total",
    "Saved articles by source and analysed topic",
    ["source", "topic"],
)

# Günlük kaynak tavanı dolduğu için o tur atlanan kaynaklar (S2) — tavanları
# ayarlamak için ölçüm: hangi kaynak sürekli tavana çarpıyor?
source_capped_total = Counter(
    "nexstream_source_capped_total",
    "Scrape runs skipped because the source hit its daily cap",
    ["source"],
)

groq_latency_seconds = Histogram(
    "nexstream_groq_latency_seconds",
    "Groq API call latency in seconds",
    buckets=[0.5, 1.0, 2.0, 3.0, 5.0, 10.0, 30.0],
)

groq_rate_limit_total = Counter(
    "nexstream_groq_rate_limit_total",
    "Total Groq API rate limit hits",
)

search_latency_seconds = Histogram(
    "nexstream_search_latency_seconds",
    "Search endpoint latency in seconds",
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)

# Nötr fallback bilinçli olarak sessizdir; bu sayaç Grafana'nın "analiz kalitesi
# sessizce bozuldu mu" uyarısını besler (infra/grafana/provisioning/alerting/).
analysis_fallback_total = Counter(
    "nexstream_analysis_fallback_total",
    "Total times ALL analyzers failed and a neutral default was returned",
)

# Sorgu genişletme de fail-open: hata aramayı bozmaz, tek sinyal bu sayaçtır. `result`:
# hit (cache) / expanded (≥1 terim) / empty (başarılı ama 0 terim) / error (istek ya da
# parse başarısız).
query_expansion_total = Counter(
    "nexstream_query_expansion_total",
    "Total query expansion attempts by result",
    ["result"],
)

# Groq'un `usage` alanından gelen GERÇEK token tüketimi (model başına).
# `kind`: "prompt" | "completion".
groq_tokens_total = Counter(
    "nexstream_groq_tokens_total",
    "Total Groq tokens consumed, from the API's own usage field",
    ["model", "kind"],
)

# RAG tam metin çekme. `result`: hit (cache) / hit_failed (olumsuz cache isabeti) / fetched /
# failed (ağ, HTTP, ayrıştırma) / blocked (SSRF koruması ya da kaynak 401/403/429) /
# too_short (metin kullanılamayacak kadar kısa).
# Host etiketi KASITLI yok (keyfi siteler → sınırsız kardinalite); host için loglara bak.
article_fetch_total = Counter(
    "nexstream_article_fetch_total",
    "Article full-text fetch attempts by result",
    ["result"],
)
# Soru-cevap çağrılarının token tüketimi (`groq_tokens_total` yalnız worker analizini
# sayar). `kind`: prompt | completion.
rag_tokens_total = Counter(
    "nexstream_rag_tokens_total",
    "Groq tokens consumed by RAG question answering, from the API's own usage field",
    ["kind"],
)
# RAG cevabındaki özel isim kanıttaki yazıma düzeltildiğinde artar. Beklenmedik yükselme =
# yanlış-pozitif ya da model sorunu işareti.
rag_name_corrections_total = Counter(
    "nexstream_rag_name_corrections_total",
    "RAG answers whose proper-name spelling was corrected to the evidence spelling",
)
article_fetch_seconds = Histogram(
    "nexstream_article_fetch_seconds",
    "Article full-text fetch duration in seconds",
    buckets=[0.25, 0.5, 1.0, 2.0, 3.0, 4.0, 6.0],
)

# nginx'in SUNDUĞU sertifikadan ölçülür, diskten değil: reload edilmemiş nginx eski
# sertifikayı sunmaya devam eder (bkz. scheduling/tls_expiry_job.py).
# -1 = sertifika doğrulanamadı (süresi dolmuş/isim uyuşmuyor).
tls_cert_days_remaining = Gauge(
    "nexstream_tls_cert_days_remaining",
    "Days until the TLS certificate served by nginx expires (-1 = invalid, NaN = not measured yet)",
)
# Gauge'un varsayılanı 0 — ilk ölçümden önce "0 gün kaldı" diye okunurdu. NaN,
# "henüz ölçülmedi" demektir; Grafana'nın `lt 14` koşulu NaN için tetiklenmez.
tls_cert_days_remaining.set(float("nan"))

tls_probe_failures_total = Counter(
    "nexstream_tls_probe_failures_total",
    "TLS certificate probes that could not connect to nginx",
)

analysis_pending = Gauge(
    "nexstream_analysis_pending",
    "Articles saved but not analyzed yet (Groq quota backlog)",
)
