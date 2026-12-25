"""GET /news/?limit= sınırları (15 Ekim 2026, Sentry PYTHON-FASTAPI-18/1A).

`limit` doğrulamasız SQL `LIMIT`'e gidiyordu: 999999999999999999999 (bigint
taşması) ve -1 Postgres hatası → 500. Artık 422 dönmeli, servise hiç inmemeli.
"""

import pytest
from unittest.mock import MagicMock
from tests.support import override_news_service


@pytest.mark.parametrize("bad", ["-1", "0", "999999999999999999999", "101", "abc"])
def test_news_limit_out_of_range_is_422(app_client, bad):
    svc = MagicMock()
    override_news_service(app_client, svc)
    r = app_client.get(f"/news/?limit={bad}")
    assert r.status_code == 422
    svc.list_news.assert_not_called()


def test_news_limit_valid_values_pass(app_client):
    svc = MagicMock()
    svc.list_news.return_value = []
    override_news_service(app_client, svc)
    r1 = app_client.get("/news/?limit=1")
    r2 = app_client.get("/news/?limit=100")
    assert r1.status_code == 200 and r2.status_code == 200
