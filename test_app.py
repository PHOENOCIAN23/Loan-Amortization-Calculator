"""
Test Suite for Loan Calculator with Amortization
==================================================
"""

import pytest
import json
from decimal import Decimal
from app import app, LoanEngine

TWO_PLACES = Decimal("0.01")


@pytest.fixture
def client():
    app.config["TESTING"] = True
    app.config["API_KEY"] = "test-key"
    with app.test_client() as client:
        yield client


@pytest.fixture
def headers():
    return {"X-API-Key": "test-key", "Content-Type": "application/json"}


# =============================================================================
# Engine Unit Tests
# =============================================================================

class TestLoanEngine:
    def test_monthly_payment_basic(self):
        # 1M at 18% for 12 months
        payment = LoanEngine.monthly_payment(
            Decimal("1000000"), Decimal("0.18"), 12
        )
        # Expected ~91,679.88
        assert Decimal("91000") < payment < Decimal("92000")

    def test_monthly_payment_zero_rate(self):
        payment = LoanEngine.monthly_payment(Decimal("120000"), Decimal("0"), 12)
        assert payment == Decimal("10000.00")

    def test_amortization_schedule_length(self):
        schedule = LoanEngine.amortization_schedule(
            Decimal("500000"), Decimal("0.12"), 6
        )
        assert len(schedule) == 6

    def test_schedule_ends_at_zero_balance(self):
        schedule = LoanEngine.amortization_schedule(
            Decimal("100000"), Decimal("0.10"), 12
        )
        last = schedule[-1]
        assert Decimal(last["balance"]) <= Decimal("0.01")

    def test_interest_decreases_over_time(self):
        schedule = LoanEngine.amortization_schedule(
            Decimal("1000000"), Decimal("0.15"), 24
        )
        first_interest = Decimal(schedule[0]["interest"])
        last_interest = Decimal(schedule[-1]["interest"])
        assert first_interest > last_interest

    def test_principal_increases_over_time(self):
        schedule = LoanEngine.amortization_schedule(
            Decimal("1000000"), Decimal("0.15"), 24
        )
        first_principal = Decimal(schedule[0]["principal"])
        last_principal = Decimal(schedule[-1]["principal"])
        assert last_principal > first_principal

    def test_extra_payment_shortens_term(self):
        normal = LoanEngine.amortization_schedule(
            Decimal("1000000"), Decimal("0.15"), 24
        )
        with_extra = LoanEngine.amortization_schedule(
            Decimal("1000000"), Decimal("0.15"), 24, Decimal("20000")
        )
        assert len(with_extra) < len(normal)

    def test_loan_summary(self):
        summary = LoanEngine.loan_summary(
            Decimal("5000000"), Decimal("0.18"), 36
        )
        assert summary is not None
        assert "monthly_payment" in summary
        assert "total_interest" in summary
        assert Decimal(summary["total_interest"]) > 0


# =============================================================================
# API Tests
# =============================================================================

class TestAPI:
    def test_health(self, client):
        assert client.get("/health").status_code == 200

    def test_calculate_loan(self, client, headers):
        resp = client.post("/api/v1/calculate", headers=headers, json={
            "principal": 5000000, "annual_rate": 18, "term_months": 36
        })
        assert resp.status_code == 200
        data = json.loads(resp.data)["data"]
        assert "summary" in data
        assert "schedule" in data
        assert len(data["schedule"]) == 36

    def test_calculate_with_extra_payment(self, client, headers):
        resp = client.post("/api/v1/calculate", headers=headers, json={
            "principal": 5000000, "annual_rate": 18, "term_months": 36,
            "extra_payment": 50000
        })
        data = json.loads(resp.data)["data"]
        assert data["summary"]["actual_months"] < 36
        assert data["summary"]["months_saved"] > 0

    def test_accepts_decimal_rate(self, client, headers):
        """Should accept 0.18 as well as 18."""
        resp = client.post("/api/v1/calculate", headers=headers, json={
            "principal": 1000000, "annual_rate": 0.15, "term_months": 12
        })
        assert resp.status_code == 200

    def test_zero_interest_loan(self, client, headers):
        resp = client.post("/api/v1/calculate", headers=headers, json={
            "principal": 120000, "annual_rate": 0, "term_months": 12
        })
        data = json.loads(resp.data)["data"]
        assert data["summary"]["monthly_payment"] == "10000.00"
        assert data["summary"]["total_interest"] == "0.00"

    def test_validation_negative_principal(self, client, headers):
        resp = client.post("/api/v1/calculate", headers=headers, json={
            "principal": -100, "annual_rate": 10, "term_months": 12
        })
        assert resp.status_code == 400

    def test_validation_missing_fields(self, client, headers):
        resp = client.post("/api/v1/calculate", headers=headers, json={})
        assert resp.status_code == 400

    def test_monthly_payment_endpoint(self, client, headers):
        resp = client.post("/api/v1/monthly-payment", headers=headers, json={
            "principal": 2000000, "annual_rate": 12, "term_months": 24
        })
        assert resp.status_code == 200
        data = json.loads(resp.data)["data"]
        assert "monthly_payment" in data

    def test_compare_loans(self, client, headers):
        resp = client.post("/api/v1/compare", headers=headers, json={
            "scenarios": [
                {"principal": 5000000, "annual_rate": 18, "term_months": 24, "label": "Short High Rate"},
                {"principal": 5000000, "annual_rate": 15, "term_months": 36, "label": "Long Low Rate"},
            ]
        })
        assert resp.status_code == 200
        data = json.loads(resp.data)["data"]
        assert len(data["scenarios"]) == 2
        assert "recommendations" in data
        assert data["recommendations"]["lowest_total_interest"] in ["Short High Rate", "Long Low Rate"]

    def test_compare_requires_two(self, client, headers):
        resp = client.post("/api/v1/compare", headers=headers, json={
            "scenarios": [{"principal": 100, "annual_rate": 10, "term_months": 12}]
        })
        assert resp.status_code == 400

    def test_affordability_check(self, client, headers):
        resp = client.post("/api/v1/affordability", headers=headers, json={
            "monthly_income": 500000, "monthly_expenses": 150000,
            "annual_rate": 18, "term_months": 24
        })
        assert resp.status_code == 200
        data = json.loads(resp.data)["data"]
        assert data["affordable"] is True
        assert Decimal(data["max_loan_amount"]) > 0

    def test_affordability_not_affordable(self, client, headers):
        resp = client.post("/api/v1/affordability", headers=headers, json={
            "monthly_income": 100000, "monthly_expenses": 95000,
            "annual_rate": 18, "term_months": 24, "dti_limit": 0.3
        })
        data = json.loads(resp.data)["data"]
        assert data["affordable"] is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
