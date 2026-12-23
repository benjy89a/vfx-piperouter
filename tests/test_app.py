from fastapi.testclient import TestClient

import app as web

client = TestClient(web.app)


def test_page_and_config():
    assert "PipeRouter" in client.get("/").text
    assert len(client.get("/api/config").json()["routes"]) == 5


def test_validation():
    assert client.post("/api/route", json={"text": "가" * 2001}).status_code == 422
    assert client.post("/api/route", json={"text": "렌더", "threshold": 2}).status_code == 422


def test_rate_limit():
    web._hits.clear()
    codes = [client.post("/api/route", json={"text": "ㅇㅇ"}).status_code for _ in range(11)]
    assert codes == [200] * 10 + [429]
    web._hits.clear()
