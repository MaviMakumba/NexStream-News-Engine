#!/bin/bash
# Sunucunun kendi içinden sağlık denetimi (.github/workflows/uptime.yml çağırır).
# Her sorunu yazar, en az biri varsa 1 ile çıkar.
set -uo pipefail
FAIL=0
bad() { echo "SORUN: $*"; FAIL=1; }

curl -fsSk -m 15 https://localhost/api/health >/dev/null || bad "/api/health yanit vermiyor"

# certbot 30 gün kala yeniler; 14 günün altı = yenileme ya da nginx reload bozuk.
echo | timeout 15 openssl s_client -connect localhost:443 -servername nexstreamnews.com 2>/dev/null \
  | openssl x509 -noout -checkend $((14 * 86400)) >/dev/null 2>&1 \
  || bad "sunulan TLS sertifikasi 14 gunden kisa surede bitiyor"

DISK=$(df --output=pcent / | tr -dc '0-9')
[ "$DISK" -lt 85 ] || bad "disk %$DISK dolu"

# `restart: always` crash-loop'u "running" gibi gösterir; durum + son 30 dk'ya bak.
for name in engine worker scheduler embedder frontend db redpanda chromadb redis nginx backup certbot; do
  read -r state restarts started < <(docker inspect \
    --format '{{.State.Status}} {{.RestartCount}} {{.State.StartedAt}}' "nexstream_$name" 2>/dev/null || echo "yok 0 -")
  if [ "$state" != running ]; then
    bad "nexstream_$name: $state"
  elif [ "$restarts" -gt 0 ] && [ $(( $(date +%s) - $(date -d "$started" +%s) )) -lt 1800 ]; then
    bad "nexstream_$name son 30 dk icinde coktu (restart=$restarts)"
  fi
done

# İlk yedek kurulumdan sonraki 03:00 UTC'de alınır; container 26 saatten gençse bekleme.
CREATED=$(docker inspect --format '{{.Created}}' nexstream_backup 2>/dev/null || true)
if [ -n "$CREATED" ] && [ $(( $(date +%s) - $(date -d "$CREATED" +%s) )) -gt 93600 ]; then
  [ -n "$(docker exec nexstream_backup find /backups -name 'nexstream-db-*' -mmin -1560 -size +1k)" ] \
    || bad "son 26 saatte veritabani yedegi alinmamis"
fi

[ "$FAIL" -eq 0 ] && echo "Her sey yolunda (disk %$DISK)"
exit "$FAIL"
