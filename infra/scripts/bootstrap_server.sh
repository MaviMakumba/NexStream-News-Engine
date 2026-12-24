#!/bin/bash
# Boş bir Ubuntu sunucuyu (ARM ya da x86, sağlayıcı fark etmez) NexStream için hazırlar.
# Tekrar çalıştırmak güvenlidir: var olan .env, sertifika ve swap'a DOKUNMAZ.
#
#   git clone https://github.com/MaviMakumba/NexStream-News-Engine.git
#   cd NexStream-News-Engine && bash infra/scripts/bootstrap_server.sh
#   nano .env            # betiğin "eksik" dediği anahtarları doldur
#   bash infra/scripts/bootstrap_server.sh   # ikinci çalıştırma yığını başlatır
set -euo pipefail

DOMAIN="${DOMAIN:-nexstreamnews.com}"
SWAP_GB="${SWAP_GB:-4}"
cd "$(dirname "$0")/../.."
COMPOSE="docker compose -f docker-compose.prod.yml"

# 1) Docker
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
fi
if ! docker info >/dev/null 2>&1; then
  sudo usermod -aG docker "$USER"
  echo "Docker kuruldu. SSH oturumunu kapatip ac, sonra bu betigi tekrar calistir."
  exit 0
fi

# 2) Host güvenlik duvarı: Oracle'ın Ubuntu imajı INPUT'ta 22 dışını REDDEDER
# (bulut tarafındaki Security List'ten AYRI bir katman).
if sudo iptables -S INPUT | grep -q -- '-j REJECT'; then
  for port in 80 443; do
    sudo iptables -C INPUT -p tcp --dport "$port" -j ACCEPT 2>/dev/null \
      || sudo iptables -I INPUT 1 -p tcp --dport "$port" -j ACCEPT
  done
  # Docker kurallarını dosyaya gömmemek için iptables-save yerine satır eklenir.
  if [ -f /etc/iptables/rules.v4 ] && ! sudo grep -q -- '--dport 443 ' /etc/iptables/rules.v4; then
    sudo sed -i '0,/^-A INPUT/s//-A INPUT -p tcp --dport 80 -j ACCEPT\n-A INPUT -p tcp --dport 443 -j ACCEPT\n-A INPUT/' /etc/iptables/rules.v4
  fi
fi

# 3) Swap — OOM killer'a karşı sigorta
if [ "$(swapon --noheadings --show | wc -l)" -eq 0 ]; then
  sudo fallocate -l "${SWAP_GB}G" /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile >/dev/null
  sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
  echo 'vm.swappiness=10' | sudo tee /etc/sysctl.d/99-nexstream.conf >/dev/null
  sudo sysctl -q vm.swappiness=10
fi

# 4) .env — şifreler rastgele üretilir, dış servis anahtarları elle doldurulur
if [ ! -f .env ]; then
  ( umask 077; cat > .env <<ENV
DB_USER=nexstream
DB_PASSWORD=$(openssl rand -hex 24)
DB_NAME=nexstream
API_KEY=$(openssl rand -hex 32)
GRAFANA_USER=admin
GRAFANA_PASSWORD=$(openssl rand -hex 16)
CORS_ORIGINS=https://$DOMAIN
FRONTEND_URL=https://$DOMAIN
EMAIL_FROM=NexStream <bildirim@$DOMAIN>
BACKUP_GPG_PASSPHRASE=$(openssl rand -hex 24)
# --- ELLE DOLDUR ---
GROQ_API_KEY=
RESEND_API_KEY=
GRAFANA_ALERT_EMAIL=
EMAIL_PROVIDER=resend
# BOS BIRAK: bu listeler e-posta DOGRULANMADAN yetki verir; bos DB'de adresi ilk
# kaydeden owner olur. Once kaydol + maili dogrula, sonra (DEPLOY.md, "Owner"):
#   update users set role='owner' where email='...' and email_verified;
ADMIN_EMAILS=
OWNER_EMAILS=
CONTACT_RECIPIENT_EMAIL=
# R2 yedegi icin infra/backup/rclone.conf'u da doldur: r2:nexstream-backups
RCLONE_REMOTE=
# Push bildirimi (acik anahtar repo degiskeni NEXT_PUBLIC_VAPID_PUBLIC_KEY ile AYNI olmali)
VAPID_PUBLIC_KEY=
VAPID_PRIVATE_KEY=
ENV
  )
  echo ".env olusturuldu. BACKUP_GPG_PASSPHRASE'i sunucu DISINDA da sakla: o olmadan yedek acilmaz."
fi

missing=""
for key in GROQ_API_KEY RESEND_API_KEY GRAFANA_ALERT_EMAIL; do
  grep -qE "^${key}=.+" .env || missing="$missing $key"
done
if [ -n "$missing" ]; then
  echo ".env icinde eksik:$missing"
  echo "Doldurup bu betigi tekrar calistir."
  exit 1
fi

# 5) Mount edilecek dosyalar: yoksa Docker bunları boş DİZİN olarak yaratır
[ -f infra/backup/rclone.conf ] || ( umask 077; cp infra/backup/rclone.conf.example infra/backup/rclone.conf )
mkdir -p infra/nginx/ssl
if [ ! -e infra/nginx/ssl/fullchain.pem ]; then
  # Geçici sertifika: nginx sertifikasız açılmaz. Gerçeği DEPLOY.md "Sertifika" ile alınır.
  openssl req -x509 -nodes -days 30 -newkey rsa:2048 -subj "/CN=$DOMAIN" \
    -keyout infra/nginx/ssl/privkey.pem -out infra/nginx/ssl/fullchain.pem 2>/dev/null
fi

# 6) Şemayı TEK süreçte kur: app 2 uvicorn worker'la açılır, boş DB'de ikisi
# aynı anda create_all koşarsa yarışır.
export IMAGE_TAG="${IMAGE_TAG:-main}"
$COMPOSE pull
$COMPOSE up -d --no-build --wait db
$COMPOSE run --rm --no-deps -T app python init_db.py </dev/null

bash infra/scripts/deploy_images.sh
