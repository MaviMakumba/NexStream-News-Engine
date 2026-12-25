# Sunucu kurulumu ve taşıma

Prod: Google Cloud VM, `europe-west3-a`, Ubuntu 24.04, 8 GB RAM. Site Cloudflare arkasında.

## Yeni sunucuya geçiş

1. Ubuntu 24.04 sunucu ve sabit IP aç. 80/443'ü yalnız [Cloudflare aralıklarına](https://www.cloudflare.com/ips/), 22'yi anahtarla aç.
2. Repoyu klonla, `bash infra/scripts/bootstrap_server.sh` çalıştır. Eksik dediği `.env` değerlerini doldurup tekrar çalıştır.
3. Cloudflare'de A kayıtlarını yeni IP'ye çevir, SSL modunu geçici olarak **Full** yap.
4. Sertifikayı al (aşağıda), sonra SSL modunu **Full (strict)** yap.
5. GitHub ayarlarını gir:

   | Yer | Ad |
   |---|---|
   | Repo değişkeni | `DEPLOY_ENABLED` = `true`, `DEPLOY_HOST` (yalnız elle bağlanırken okunur) |
   | `production` ortam secret'ı | `DEPLOY_SSH_KEY`, `DEPLOY_HOST`, `DEPLOY_KNOWN_HOSTS` |
   | `monitoring` ortam secret'ı | `DEPLOY_HOST`, `DEPLOY_KNOWN_HOSTS`, `MONITOR_SSH_KEY` (sunucuda `restrict,command="…check_server.sh"` ile sınırlı ayrı anahtar) |

6. **Owner:** `ADMIN_EMAILS` ve `OWNER_EMAILS` boş kalsın. Siteden kaydol, maili doğrula, sonra DB'de:
   `update users set role='owner' where email='…' and email_verified;`

## Sertifika

```bash
docker compose -f docker-compose.prod.yml run --rm --entrypoint certbot certbot certonly \
  --webroot -w /var/www/certbot --cert-name nexstreamnews.com \
  -d nexstreamnews.com -d www.nexstreamnews.com \
  --email SENIN@EPOSTAN --agree-tos --no-eff-email --non-interactive

cd infra/nginx/ssl
ln -sfn live/nexstreamnews.com/fullchain.pem fullchain.pem
ln -sfn live/nexstreamnews.com/privkey.pem  privkey.pem
cd - && docker compose -f docker-compose.prod.yml restart nginx
```

`ln` adımı atlanırsa nginx hata vermeden geçici sertifikayı sunmaya devam eder. Yenileme otomatiktir.

## Günlük işlemler

```bash
ssh -i ~/.ssh/nexstream_deploy ubuntu@<sunucu>           # repo: ~/NexStream-News-Engine
IMAGE_TAG=<eski-sha> bash infra/scripts/deploy_images.sh # önceki sürüme dön (son 3 sürüm sunucuda)
docker exec nexstream_backup /usr/local/bin/backup.sh    # elle yedek
```

Deploy otomatiktir: `main`'e merge → test → imaj → SSH. Grafana: `https://nexstreamnews.com/grafana/`.

Eski AWS / Oracle / DuckDNS notları: [docs/arsiv/deploy-aws-oracle.md](docs/arsiv/deploy-aws-oracle.md)
