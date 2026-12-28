"""Kiểm tra trạng thái health khi kết nối database hoạt động, lỗi hoặc chưa cấu hình."""
import pytest
from sqlalchemy.exc import OperationalError


@pytest.mark.parametrize("account,operational,status", [
    ("up", "up", 200), ("up", "down", 503),
    ("down", "up", 503), ("down", "down", 503),
])
def test_health(client, account_engine, operational_engine, monkeypatch, account, operational, status):
    def fail():
        raise OperationalError("SELECT 1", {}, Exception("private-connection-details"))

    if account == "down":
        monkeypatch.setattr(account_engine, "connect", fail)
    if operational == "down":
        monkeypatch.setattr(operational_engine, "connect", fail)
    response = client.get("/api/v1/health")
    assert response.status_code == status
    assert response.json()["success"] == (status == 200)
    assert response.json()["data"]["databases"] == {"account": account, "operational": operational}
    assert "private-connection-details" not in response.text


def test_health_account_only(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["data"]["databases"] == {"account": "up", "operational": "not_configured"}
