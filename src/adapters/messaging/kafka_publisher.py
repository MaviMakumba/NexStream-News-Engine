"""Kafka producer adapter'ı — scheduler'ın scrape görevlerini kuyruğa atar.

start() retry'lıdır: broker app'ten geç ayağa kalkarsa servis çökmez.
"""

import asyncio
import json
import logging
from typing import Optional
from aiokafka import AIOKafkaProducer
from src.domain.ports.messaging_port import MessagePublisherPort

logger = logging.getLogger(__name__)


class KafkaPublisherAdapter(MessagePublisherPort):
    def __init__(self, bootstrap_servers: str):
        self._bootstrap_servers = bootstrap_servers
        self.producer: Optional[AIOKafkaProducer] = None

    async def start(self, delay: float = 3.0) -> None:
        """Kafka gelene kadar dener. API bunu arka planda koşar: broker kapalıyken site yine açılır.

        Her denemede yeni producer kurulur; aiokafka başarısız start() sonrası aynısını kabul etmez.
        """
        while self.producer is None:
            producer = AIOKafkaProducer(bootstrap_servers=self._bootstrap_servers)
            try:
                await producer.start()
                self.producer = producer
                logger.info("Kafka'ya bağlanıldı.")
            except BaseException as e:  # iptalde de yarım bağlantı açık kalmasın
                await producer.stop()
                if not isinstance(e, Exception):
                    raise
                logger.warning("Kafka'ya bağlanılamadı, %.0f sn sonra yeniden: %s", delay, e)
                await asyncio.sleep(delay)

    async def stop(self) -> None:
        if self.producer is not None:
            await self.producer.stop()

    async def publish(self, topic: str, message: dict) -> bool:
        if self.producer is None:
            logger.error("Kafka bağlı değil, mesaj gönderilemedi: %s", topic)
            return False
        try:
            message_bytes = json.dumps(message).encode("utf-8")
            await self.producer.send_and_wait(topic, message_bytes)
            return True
        except Exception as e:
            logger.error("Kafka yayın hatası: %s", e)
            return False
