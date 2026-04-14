# Loan Calculator with Amortization Schedule

A financial math API computing loan payments, full amortization schedules, early payoff scenarios, loan comparisons, and affordability checks. Handles decimal precision correctly — critical for banking applications.

## Features

- **Monthly Payment Calculation** — Standard amortization formula with precise decimal math
- **Full Amortization Schedule** — Month-by-month principal/interest breakdown
- **Extra Payment Simulation** — See how extra payments shorten term and reduce interest
- **Loan Comparison** — Compare up to 5 scenarios side-by-side with recommendations
- **Affordability Calculator** — Reverse-calculate max loan from income using DTI ratios
- **Flexible Rate Input** — Accepts both percentage (18) and decimal (0.18) formats
- **Zero-Interest Support** — Handles interest-free loans correctly

## Quick Start

```bash
git clone https://github.com/yourusername/loan-amortization-calculator.git
cd loan-amortization-calculator
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python app.py        # Runs on :5007
pytest test_app.py -v
```

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/calculate` | Full calculation with amortization schedule |
| `POST` | `/api/v1/monthly-payment` | Quick monthly payment calculation |
| `POST` | `/api/v1/compare` | Compare multiple loan scenarios |
| `POST` | `/api/v1/affordability` | Calculate max affordable loan amount |

## Example

```bash
curl -X POST http://localhost:5007/api/v1/calculate \
  -H "X-API-Key: dev-api-key-change-in-production" \
  -H "Content-Type: application/json" \
  -d '{"principal": 5000000, "annual_rate": 18.5, "term_months": 36, "extra_payment": 50000}'
```

## Design Decisions

- **Decimal arithmetic**: All calculations use Python's `Decimal` type with explicit rounding, avoiding the floating-point errors that plague naive financial calculations.
- **Amortization-based**: Rather than simple interest, this uses the standard declining-balance amortization formula used by real banks and mortgage lenders.
- **DTI-based affordability**: The affordability endpoint uses Debt-to-Income ratio (default 40%), a standard metric in Nigerian and global consumer lending.

## License

MIT
