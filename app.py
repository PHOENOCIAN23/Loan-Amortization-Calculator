"""
Loan Calculator with Amortization Schedule
============================================
A financial math API computing loan payments, full amortization schedules,
early payoff scenarios, and loan comparisons. Handles decimal precision
correctly — critical for banking applications.
"""

from flask import Flask, request, jsonify
from functools import wraps
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING
from datetime import datetime, timezone
import hmac
import os
import uuid
import math

app = Flask(__name__)
app.config["API_KEY"] = os.getenv("API_KEY", "dev-api-key-change-in-production")

TWO_PLACES = Decimal("0.01")


# =============================================================================
# Loan Math Engine
# =============================================================================

class LoanEngine:
    """Core loan calculation engine with precise decimal arithmetic."""

    @staticmethod
    def monthly_payment(principal, annual_rate, term_months):
        """
        Calculate fixed monthly payment using the standard amortization formula:
        M = P * [r(1+r)^n] / [(1+r)^n - 1]
        """
        if annual_rate == 0:
            return (principal / term_months).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

        monthly_rate = annual_rate / Decimal(12)
        factor = (1 + monthly_rate) ** term_months
        payment = principal * (monthly_rate * factor) / (factor - 1)
        return payment.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    @staticmethod
    def amortization_schedule(principal, annual_rate, term_months, extra_payment=Decimal("0")):
        """
        Generate full amortization schedule showing principal/interest
        breakdown for each month.
        """
        if term_months <= 0 or principal <= 0:
            return []

        monthly_rate = annual_rate / Decimal(12) if annual_rate > 0 else Decimal(0)
        payment = LoanEngine.monthly_payment(principal, annual_rate, term_months)
        balance = principal
        schedule = []
        total_interest = Decimal(0)
        total_principal_paid = Decimal(0)

        for month in range(1, term_months + 1):
            interest = (balance * monthly_rate).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
            principal_portion = payment - interest + extra_payment

            # Don't overpay on the last payment
            if principal_portion > balance + interest:
                principal_portion = balance
                actual_payment = principal_portion + interest
            else:
                actual_payment = payment + extra_payment
                principal_portion = actual_payment - interest

            if balance <= 0:
                break

            if principal_portion > balance:
                principal_portion = balance
                actual_payment = principal_portion + interest

            balance -= principal_portion
            if balance < 0:
                balance = Decimal(0)

            total_interest += interest
            total_principal_paid += principal_portion

            schedule.append({
                "month": month,
                "payment": str(actual_payment.quantize(TWO_PLACES)),
                "principal": str(principal_portion.quantize(TWO_PLACES)),
                "interest": str(interest.quantize(TWO_PLACES)),
                "balance": str(balance.quantize(TWO_PLACES)),
                "total_interest_paid": str(total_interest.quantize(TWO_PLACES)),
            })

            if balance <= 0:
                break

        return schedule

    @staticmethod
    def loan_summary(principal, annual_rate, term_months, extra_payment=Decimal("0")):
        """Calculate comprehensive loan summary."""
        payment = LoanEngine.monthly_payment(principal, annual_rate, term_months)
        schedule = LoanEngine.amortization_schedule(
            principal, annual_rate, term_months, extra_payment
        )

        if not schedule:
            return None

        total_paid = sum(Decimal(s["payment"]) for s in schedule)
        total_interest = Decimal(schedule[-1]["total_interest_paid"]) if schedule else Decimal(0)
        actual_months = len(schedule)

        return {
            "principal": str(principal.quantize(TWO_PLACES)),
            "annual_rate": str((annual_rate * 100).quantize(TWO_PLACES)) + "%",
            "term_months": term_months,
            "monthly_payment": str(payment),
            "extra_monthly_payment": str(extra_payment.quantize(TWO_PLACES)),
            "total_paid": str(total_paid.quantize(TWO_PLACES)),
            "total_interest": str(total_interest.quantize(TWO_PLACES)),
            "actual_months": actual_months,
            "months_saved": term_months - actual_months,
            "interest_saved": str(
                (payment * term_months - total_paid).quantize(TWO_PLACES)
            ) if extra_payment > 0 else "0.00",
        }


# =============================================================================
# Helpers
# =============================================================================

def require_api_key(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        api_key = request.headers.get("X-API-Key")
        if not api_key or not hmac.compare_digest(api_key, app.config["API_KEY"]):
            return jsonify({"error": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return decorated


def parse_loan_params(data):
    """Validate and parse loan parameters."""
    errors = []
    try:
        principal = Decimal(str(data.get("principal", 0)))
        if principal <= 0:
            errors.append("principal must be positive")
    except Exception:
        errors.append("Invalid principal format")
        principal = None

    try:
        rate_input = data.get("annual_rate", 0)
        annual_rate = Decimal(str(rate_input))
        # Accept percentage (e.g., 15) or decimal (e.g., 0.15)
        if annual_rate > 1:
            annual_rate = annual_rate / Decimal(100)
        if annual_rate < 0:
            errors.append("annual_rate cannot be negative")
    except Exception:
        errors.append("Invalid annual_rate format")
        annual_rate = None

    try:
        term_months = int(data.get("term_months", 0))
        if term_months <= 0:
            errors.append("term_months must be positive")
    except Exception:
        errors.append("Invalid term_months format")
        term_months = None

    return principal, annual_rate, term_months, errors


# =============================================================================
# Routes
# =============================================================================

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy", "service": "loan-amortization-calculator", "version": "1.0.0"})


@app.route("/api/v1/calculate", methods=["POST"])
@require_api_key
def calculate_loan():
    """
    Calculate loan details with full amortization schedule.

    Body:
    {
        "principal": 5000000,
        "annual_rate": 18.5,      // percentage or decimal (18.5 or 0.185)
        "term_months": 36,
        "extra_payment": 50000    // optional extra monthly payment
    }
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "Request body required"}), 400

    principal, annual_rate, term_months, errors = parse_loan_params(data)
    if errors:
        return jsonify({"error": "Validation failed", "details": errors}), 400

    extra = Decimal(str(data.get("extra_payment", 0)))
    if extra < 0:
        return jsonify({"error": "extra_payment cannot be negative"}), 400

    summary = LoanEngine.loan_summary(principal, annual_rate, term_months, extra)
    if not summary:
        return jsonify({"error": "Could not calculate loan"}), 400

    schedule = LoanEngine.amortization_schedule(principal, annual_rate, term_months, extra)

    return jsonify({
        "data": {
            "summary": summary,
            "schedule": schedule,
        }
    })


@app.route("/api/v1/monthly-payment", methods=["POST"])
@require_api_key
def get_monthly_payment():
    """Quick endpoint to get just the monthly payment amount."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "Request body required"}), 400

    principal, annual_rate, term_months, errors = parse_loan_params(data)
    if errors:
        return jsonify({"error": "Validation failed", "details": errors}), 400

    payment = LoanEngine.monthly_payment(principal, annual_rate, term_months)
    return jsonify({
        "data": {
            "monthly_payment": str(payment),
            "principal": str(principal.quantize(TWO_PLACES)),
            "annual_rate": str((annual_rate * 100).quantize(TWO_PLACES)) + "%",
            "term_months": term_months,
        }
    })


@app.route("/api/v1/compare", methods=["POST"])
@require_api_key
def compare_loans():
    """
    Compare multiple loan scenarios side by side.

    Body:
    {
        "scenarios": [
            {"principal": 5000000, "annual_rate": 18, "term_months": 24},
            {"principal": 5000000, "annual_rate": 15, "term_months": 36}
        ]
    }
    """
    data = request.get_json()
    if not data or not data.get("scenarios"):
        return jsonify({"error": "scenarios array required"}), 400

    scenarios = data["scenarios"]
    if len(scenarios) < 2:
        return jsonify({"error": "At least 2 scenarios required for comparison"}), 400
    if len(scenarios) > 5:
        return jsonify({"error": "Maximum 5 scenarios allowed"}), 400

    results = []
    for i, sc in enumerate(scenarios):
        principal, annual_rate, term_months, errors = parse_loan_params(sc)
        if errors:
            return jsonify({"error": f"Scenario {i + 1}: {', '.join(errors)}"}), 400

        extra = Decimal(str(sc.get("extra_payment", 0)))
        summary = LoanEngine.loan_summary(principal, annual_rate, term_months, extra)
        if summary:
            summary["scenario"] = i + 1
            summary["label"] = sc.get("label", f"Scenario {i + 1}")
            results.append(summary)

    # Find best options
    if results:
        lowest_payment = min(results, key=lambda x: Decimal(x["monthly_payment"]))
        lowest_interest = min(results, key=lambda x: Decimal(x["total_interest"]))
        lowest_total = min(results, key=lambda x: Decimal(x["total_paid"]))

    return jsonify({
        "data": {
            "scenarios": results,
            "recommendations": {
                "lowest_monthly_payment": lowest_payment["label"],
                "lowest_total_interest": lowest_interest["label"],
                "lowest_total_cost": lowest_total["label"],
            } if results else {}
        }
    })


@app.route("/api/v1/affordability", methods=["POST"])
@require_api_key
def check_affordability():
    """
    Check how much a borrower can afford.

    Body:
    {
        "monthly_income": 500000,
        "monthly_expenses": 200000,
        "annual_rate": 18,
        "term_months": 24,
        "dti_limit": 0.4           // optional, default 40%
    }
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "Request body required"}), 400

    try:
        income = Decimal(str(data["monthly_income"]))
        expenses = Decimal(str(data.get("monthly_expenses", 0)))
        annual_rate = Decimal(str(data["annual_rate"]))
        if annual_rate > 1:
            annual_rate = annual_rate / Decimal(100)
        term_months = int(data["term_months"])
        dti_limit = Decimal(str(data.get("dti_limit", "0.4")))
    except (KeyError, ValueError, TypeError) as e:
        return jsonify({"error": f"Missing or invalid field: {e}"}), 400

    max_payment = (income * dti_limit) - expenses
    if max_payment <= 0:
        return jsonify({"data": {
            "affordable": False,
            "reason": "Monthly expenses exceed DTI-adjusted income",
            "max_monthly_payment": "0.00",
            "max_loan_amount": "0.00",
        }})

    # Reverse-calculate max principal from max payment
    monthly_rate = annual_rate / Decimal(12)
    if monthly_rate > 0:
        factor = (1 + monthly_rate) ** term_months
        max_principal = max_payment * (factor - 1) / (monthly_rate * factor)
    else:
        max_principal = max_payment * term_months

    return jsonify({
        "data": {
            "affordable": True,
            "max_monthly_payment": str(max_payment.quantize(TWO_PLACES)),
            "max_loan_amount": str(max_principal.quantize(TWO_PLACES)),
            "annual_rate": str((annual_rate * 100).quantize(TWO_PLACES)) + "%",
            "term_months": term_months,
            "dti_limit": str((dti_limit * 100).quantize(TWO_PLACES)) + "%",
        }
    })


if __name__ == "__main__":
    app.run(debug=True, port=5007)
