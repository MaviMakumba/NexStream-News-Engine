"use client";

import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";
import type { PostHog } from "posthog-js";
import { stripUrlSecrets } from "@/lib/analytics-privacy";

// Kullanım ölçümü. NEXT_PUBLIC_POSTHOG_KEY boşsa hiçbir şey yüklenmez.
// - Kütüphane (~350 KB) ayrı parçada, sayfa açıldıktan sonra iner.
// - `persistence: "memory"`: tarayıcıya çerez/yerel kayıt yazılmaz, ziyaretçi oturumlar arası izlenmez.
// - App Router tam yenileme yapmadığı için sayfa görüntülemeleri elle gönderilir.
const POSTHOG_KEY = process.env.NEXT_PUBLIC_POSTHOG_KEY ?? "";
const POSTHOG_HOST = process.env.NEXT_PUBLIC_POSTHOG_HOST ?? "https://us.i.posthog.com";

let client: Promise<PostHog | null> | null = null;

function loadClient(): Promise<PostHog | null> {
  client ??= import("posthog-js")
    .then(({ default: posthog }) => {
      posthog.init(POSTHOG_KEY, {
        api_host: POSTHOG_HOST,
        persistence: "memory",
        person_profiles: "identified_only",
        capture_pageview: false,
        autocapture: true,
        mask_all_text: true, // tıklanan öğenin metni (API anahtarı, e-posta) gitmesin
        disable_session_recording: true,
        before_send: (event) => (event ? stripUrlSecrets(event) : event),
      });
      return posthog;
    })
    .catch(() => null); // ölçüm asla sayfayı bozmamalı
  return client;
}

export function AnalyticsProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const lastPath = useRef<string | null>(null);

  useEffect(() => {
    if (!POSTHOG_KEY || lastPath.current === pathname) return;
    lastPath.current = pathname;
    const url = window.location.href;
    void loadClient().then((posthog) => posthog?.capture("$pageview", { $current_url: url }));
  }, [pathname]);

  return <>{children}</>;
}
