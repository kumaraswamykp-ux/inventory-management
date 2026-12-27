"""
Tests for restocking API endpoints.
"""
from datetime import date, timedelta

import pytest

import main


@pytest.fixture(autouse=True)
def clear_submitted_orders():
    """Submitted orders live in module state, so isolate every test."""
    main.submitted_restocking_orders.clear()
    yield
    main.submitted_restocking_orders.clear()


class TestRestockingEndpoints:
    """Test suite for restocking endpoints."""

    @pytest.mark.parametrize("budget", [0, 100, 5000, 15000, 1000000])
    def test_recommendations_stay_within_budget(self, client, budget):
        data = client.get(f"/api/restocking/recommendations?budget={budget}").json()

        assert data["total_cost"] <= budget
        assert abs(data["total_cost"] + data["remaining_budget"] - budget) < 0.01
        for item in data["items"]:
            assert 0 < item["quantity"] <= item["demand_gap"]
            assert abs(item["line_total"] - item["quantity"] * item["unit_cost"]) < 0.01

    def test_recommendations_ordered_by_demand_gap(self, client):
        data = client.get("/api/restocking/recommendations?budget=1000000").json()

        gaps = [item["demand_gap"] for item in data["items"]]
        assert gaps == sorted(gaps, reverse=True)
        # Falling demand is never restocked
        assert "MTR-304" not in [item["sku"] for item in data["items"]]
        assert abs(data["total_cost"] - data["full_cost"]) < 0.01

    def test_exact_budget_buys_everything(self, client):
        full = client.get("/api/restocking/recommendations?budget=0").json()["full_cost"]
        data = client.get(f"/api/restocking/recommendations?budget={full}").json()

        assert data["remaining_budget"] == 0
        assert all(i["quantity"] == i["demand_gap"] for i in data["items"])

    @pytest.mark.parametrize("query", ["", "?budget=-1", "?budget=inf", "?budget=abc"])
    def test_invalid_budget(self, client, query):
        assert client.get(f"/api/restocking/recommendations{query}").status_code == 422

    def test_submit_order(self, client):
        response = client.post("/api/restocking/orders", json={"budget": 15000})
        assert response.status_code == 201

        order = response.json()
        assert order["status"] == "Submitted"
        assert order["lead_time_days"] == max(i["lead_time_days"] for i in order["items"])
        expected = date.fromisoformat(order["order_date"]) + timedelta(days=order["lead_time_days"])
        assert order["expected_delivery"] == expected.isoformat()
        assert client.get("/api/restocking/orders").json() == [order]

    def test_orders_listed_newest_first(self, client):
        client.post("/api/restocking/orders", json={"budget": 1000})
        client.post("/api/restocking/orders", json={"budget": 2000})

        numbers = [o["order_number"] for o in client.get("/api/restocking/orders").json()]
        assert numbers == sorted(numbers, reverse=True)
        assert len(set(numbers)) == 2

    def test_submit_with_too_small_budget(self, client):
        response = client.post("/api/restocking/orders", json={"budget": 1})

        assert response.status_code == 400
        assert client.get("/api/restocking/orders").json() == []
