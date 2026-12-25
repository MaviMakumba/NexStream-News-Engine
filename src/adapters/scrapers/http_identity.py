"""Dış sitelere giden tüm HTTP istemcilerinin paylaştığı tarayıcı kimliği.

Çıplak "Mozilla/5.0" bilinen bir bot imzasıdır, bazı WAF'lar (ör. AA) reddeder. RSS ve
makale çekicisi AYNI sabiti kullanır.
"""

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

# Bazı RSS sunucuları (Guardian, CoinDesk) bulut IP'sinden gelen TARAYICI kimliğini
# reddeder ama sıradan bir RSS okuyucuyu kabul eder.
FEED_READER_USER_AGENT = "RSSReader/1.0"
