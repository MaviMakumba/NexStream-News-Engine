"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { useRouter } from "next/navigation";
import { useSettings } from "@/lib/settings-context";
import { BASE, fetchNews, fetchTrending, fetchSources } from "@/lib/api";
import { useLiveFeedContext } from "@/lib/live-feed-context";
import type { LiveArticle } from "@/lib/useLiveFeed";
import type { Article, TrendingEntity } from "@/lib/types";
import { NewsCard } from "@/components/NewsCard";
import { TrendingPills } from "@/components/TrendingPills";
import { TOPICS } from "@/lib/topics";
import { TOPIC_LABELS, SENTIMENT_LABELS, UI } from "@/lib/i18n";

function liveToArticle(a: LiveArticle): Article {
  return {
    id: a.id, title: a.title, source: a.source, url: a.url, content: "",
    summary: a.summary, sentiment_label: (a.sentiment_label ?? undefined) as Article["sentiment_label"],
    topic: a.topic ?? undefined, created_at: a.created_at ?? new Date().toISOString(),
  };
}

/** `first` sırası korunur, `second`den yalnız yeni kimlikler eklenir (React anahtarı çakışmasın). */
function mergeById(first: Article[], second: Article[]): Article[] {
  const ids = new Set(first.map((a) => a.id));
  return [...first, ...second.filter((a) => !ids.has(a.id))];
}

const TOPIC_VALUES    = ["", ...TOPICS.map((t) => t.id)];
const SENTIMENT_VALUES = ["", "Positive", "Negative", "Neutral"];

export default function DashboardPage() {
  const { lang } = useSettings();
  const router = useRouter();
  const t = UI[lang];

  const [articles,        setArticles]        = useState<Article[]>([]);
  const [trending,        setTrending]        = useState<TrendingEntity[]>([]);
  const [trendingLoaded,  setTrendingLoaded]  = useState(false);
  const [sources,         setSources]         = useState<string[]>([]);
  const [loading,         setLoading]         = useState(true);
  const [failed,          setFailed]          = useState(false);
  const requestSeq = useRef(0);
  const [cursor,          setCursor]          = useState<string | null>(null);
  const [hasMore,         setHasMore]         = useState(true);
  const [sentiment,       setSentiment]       = useState("");
  const [topic,           setTopic]           = useState("");
  const [source,          setSource]          = useState("");
  const [minQuality,      setMinQuality]      = useState<number | undefined>(undefined);

  // WebSocket'ten gelen yeni haberleri listenin başına canlı ekler (F5 gerektirmez).
  const { articles: liveArticles } = useLiveFeedContext();
  const seenLiveIds = useRef<Set<number>>(new Set(liveArticles.map((a) => a.id)));
  useEffect(() => {
    // Bir turda birden çok haber gelebilir; yalnız ilkine bakmak diğerlerini kaybediyordu.
    const fresh = liveArticles.filter((a) => !seenLiveIds.current.has(a.id));
    if (fresh.length === 0) return;
    fresh.forEach((a) => seenLiveIds.current.add(a.id));
    // min_quality WS payload'ında yok — doğrulayamadığımız bir filtreyi sessizce
    // ihlal etmemek için bu durumda hiç enjekte etmiyoruz.
    if (minQuality != null) return;
    const matching = fresh.filter((a) =>
      (!sentiment || a.sentiment_label === sentiment) && (!topic || a.topic === topic) && (!source || a.source === source));
    setArticles((prev) => mergeById(matching.map(liveToArticle), prev));
  }, [liveArticles, sentiment, topic, source, minQuality]);

  const load = useCallback(async (reset: boolean, cur: string | null) => {
    // Filtre hızlı değişince geç gelen ESKİ cevap yeni listenin üzerine yazmasın.
    const seq = ++requestSeq.current;
    setLoading(true);
    setFailed(false);
    if (reset) setArticles([]);
    try {
      const page = await fetchNews({
        limit: 20,
        cursor: reset ? null : cur,
        sentiment: sentiment || undefined,
        topic:     topic     || undefined,
        source:    source    || undefined,
        min_quality: minQuality,
      });
      if (seq !== requestSeq.current) return;
      setArticles((prev) => reset ? page.items : mergeById(prev, page.items));
      setCursor(page.next_cursor);
      setHasMore(page.next_cursor !== null);
    } catch (e) {
      console.error("fetchNews:", e);
      if (seq === requestSeq.current) setFailed(true);
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  }, [sentiment, topic, source, minQuality]);

  // Reset on filter change
  useEffect(() => {
    setCursor(null);
    load(true, null);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sentiment, topic, source, minQuality]);

  // Trending + sources once on mount
  useEffect(() => {
    fetchTrending(6, 12)
      .then((r) => { setTrending(r.entities ?? []); })
      .catch(() => {})
      .finally(() => setTrendingLoaded(true));
    fetchSources().then(setSources).catch(() => {});
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>

      {/* Trending */}
      {trendingLoaded && (
        <div>
          <p className="section-label" style={{ marginBottom: 10 }}>{t.trending}</p>
          {trending.length > 0
            ? <TrendingPills
                entities={trending}
                onSelect={(name) => router.push(`/dashboard/search?q=${encodeURIComponent(name)}`)}
              />
            : <span style={{ fontSize: "0.8rem", color: "var(--text3)" }}>{t.noTrending}</span>
          }
        </div>
      )}
      {!trendingLoaded && (
        <div style={{ height: 36, background: "var(--border)", borderRadius: 9999, width: 200,
                      opacity: 0.3, animation: "glow-pulse 2s ease-in-out infinite" }} />
      )}

      {/* Filters */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {[
          {
            value: sentiment, onChange: setSentiment,
            options: SENTIMENT_VALUES.map((v) => ({ value: v, label: SENTIMENT_LABELS[lang][v] ?? v })),
          },
          {
            value: topic, onChange: setTopic,
            options: TOPIC_VALUES.map((v) => ({ value: v, label: TOPIC_LABELS[lang][v] ?? v })),
          },
        ].map(({ value, onChange, options }, i) => (
          <select key={i} value={value} onChange={(e) => onChange(e.target.value)}
                  className="input" style={{ width: "auto", fontSize: "0.84rem" }}>
            {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        ))}
        <select value={source} onChange={(e) => setSource(e.target.value)}
                className="input" style={{ width: "auto", fontSize: "0.84rem" }}>
          <option value="">{t.allSources}</option>
          {sources.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <select value={minQuality?.toString() ?? ""}
                onChange={(e) => setMinQuality(e.target.value ? Number(e.target.value) : undefined)}
                className="input" style={{ width: "auto", fontSize: "0.84rem" }}>
          <option value="">{t.allQualities}</option>
          <option value="0.4">{t.qualityMed}</option>
          <option value="0.6">{t.qualityHigh}</option>
        </select>
      </div>

      {/* Header */}
      <div style={{ display: "flex", alignItems: "center" }}>
        <h1 style={{ fontSize: "1rem", fontWeight: 700, color: "var(--text)", flex: 1 }}>
          {t.latestNews}
          {articles.length > 0 && (
            <span style={{ color: "var(--text3)", fontWeight: 400, fontSize: "0.82rem", marginLeft: 8 }}>
              ({articles.length})
            </span>
          )}
        </h1>
        <a href={`${BASE}/feed.xml`} target="_blank"
           className="tap" style={{ fontSize: "0.75rem", color: "var(--text3)", textDecoration: "none", transition: "color 0.15s" }}
           onMouseEnter={(e) => (e.currentTarget.style.color = "var(--accent)")}
           onMouseLeave={(e) => (e.currentTarget.style.color = "var(--text3)")}>
          RSS →
        </a>
      </div>

      {/* Skeleton loader */}
      {loading && articles.length === 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {[...Array(5)].map((_, i) => (
            <div key={i} className="card" style={{ opacity: 0.35 }}>
              <div style={{ height: 10, background: "var(--border2)", borderRadius: 4, width: "25%", marginBottom: 14 }} />
              <div style={{ height: 14, background: "var(--border2)", borderRadius: 4, width: "75%", marginBottom: 8 }} />
              <div style={{ height: 12, background: "var(--border2)", borderRadius: 4, width: "55%" }} />
            </div>
          ))}
        </div>
      )}

      {/* Articles */}
      {articles.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {articles.map((a) => <NewsCard key={a.id} article={a} />)}
        </div>
      )}

      {!loading && failed && (
        <div role="alert" style={{ textAlign: "center", padding: "32px 0", color: "var(--text2)" }}>
          <p style={{ fontSize: "0.9rem", marginBottom: 12 }}>{t.newsLoadFailed}</p>
          <button onClick={() => load(articles.length === 0, cursor)} className="btn-secondary">{t.retry}</button>
        </div>
      )}
      {!loading && !failed && articles.length === 0 && (
        <p style={{ textAlign: "center", padding: "40px 0", fontSize: "0.9rem", color: "var(--text3)" }}>{t.newsEmpty}</p>
      )}

      {/* Pagination */}
      {hasMore && !loading && !failed && (
        <div style={{ textAlign: "center", paddingTop: 8 }}>
          <button onClick={() => load(false, cursor)} className="btn-secondary">{t.loadMore}</button>
        </div>
      )}
      {loading && articles.length > 0 && (
        <div style={{ textAlign: "center", color: "var(--text3)", fontSize: "0.84rem", padding: "8px 0" }}>
          {t.loading}
        </div>
      )}
    </div>
  );
}
