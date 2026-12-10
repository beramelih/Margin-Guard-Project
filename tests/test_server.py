"""Integration tests for FastAPI backend server endpoints."""

from fastapi.testclient import TestClient
import pytest
from server import app


@pytest.fixture
def client():
    return TestClient(app)


def test_health_endpoint(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"


def test_demo_and_analytics_endpoint(client):
    res = client.post("/api/demo")
    assert res.status_code == 200
    data = res.json()

    assert "kpis" in data
    assert "charts" in data
    assert "findings" in data
    assert "price_recommendations" in data

    # Check KPIs
    kpis = data["kpis"]
    assert kpis["total_deduplicated_risk_tl"] > 0
    assert kpis["total_leaks_count"] > 0
    assert kpis["critical_count"] > 0

    # Check charts
    charts = data["charts"]
    assert len(charts["category_loss"]) > 0
    assert len(charts["supplier_loss"]) > 0
    assert len(charts["monthly_trend"]) == 12
    assert len(charts["rule_breakdown"]) > 0

    # Check Excel and CSV export
    excel_res = client.get("/api/export/excel")
    assert excel_res.status_code == 200
    assert len(excel_res.content) > 5000

    csv_res = client.get("/api/export/csv")
    assert csv_res.status_code == 200
    assert len(csv_res.content) > 1000

    # Check Dismissing a finding
    if data["findings"]:
        finding_id = data["findings"][0]["id"]
        dismiss_res = client.post(
            "/api/dismiss",
            json={"finding_id": finding_id, "reason": "Test dismiss"}
        )
        assert dismiss_res.status_code == 200
