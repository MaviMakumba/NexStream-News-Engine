"""Kafka ya da Chroma kapalıyken API açılmalı ve onlar gelince kendiliğinden düzelmeli."""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.adapters.messaging import kafka_publisher
from src.adapters.search import chroma_search_repository as chroma


@pytest.mark.asyncio
async def test_publish_fails_fast_until_kafka_arrives():
    broken, healthy = AsyncMock(), AsyncMock()
    broken.start.side_effect = ConnectionError("kapalı")
    adapter = kafka_publisher.KafkaPublisherAdapter("x:1")
    assert await adapter.publish("t", {}) is False
    with patch.object(kafka_publisher, "AIOKafkaProducer", side_effect=[broken, healthy]):
        await adapter.start(delay=0)
    broken.stop.assert_awaited_once()
    assert await adapter.publish("t", {}) is True


@pytest.mark.asyncio
async def test_shutdown_while_kafka_is_still_missing():
    producer = AsyncMock()

    async def hang():
        await asyncio.sleep(60)

    producer.start.side_effect = hang
    adapter = kafka_publisher.KafkaPublisherAdapter("x:1")
    with patch.object(kafka_publisher, "AIOKafkaProducer", return_value=producer):
        task = asyncio.create_task(adapter.start())
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    producer.stop.assert_awaited_once()
    await adapter.stop()


def test_search_recovers_when_chroma_comes_back():
    client = MagicMock()
    client.get_or_create_collection.return_value.query.return_value = {
        "ids": [["7"]], "metadatas": [[{"title": "t"}]], "distances": [[0.1]]}
    with patch.object(chroma.chromadb, "HttpClient", side_effect=[ConnectionError("kapalı"), client]):
        repo = chroma.ChromaSearchRepository(embedder=MagicMock())
        assert repo.search("x") == []
        assert [r["id"] for r in repo.search("x")] == ["7"]
