# Dharti Agri Rentals — Agri Equipment Rental Management System

Dharti Agri Rentals is a role-based farm-equipment rental system for practical village operations: farmers request machinery, the office runs a transparent queue, operators execute field work, mechanics manage breakdowns, and owners track revenue and costs.

## Tech stack

- Flask
- Flask-SQLAlchemy
- SQLite
- Bootstrap 5

## Key features

- Monsoon-ready bookings with a Hindi confirmation message and a visible, fair queue.
- Admin assignment with machine/operator overlap protection.
- Mobile job logs for hour meters, acres, finished-field photos, and diesel fills.
- Small-tool checkout, deposits, late fees, damage deductions, and refunds.
- Breakdown/repair logging, spare-part stock alerts, and one-click Straw Reaper follow-up after harvesting.
- Farmer confirmation creates an automatic bill with 0% GST; khata payments support cash and UPI.
- Operator payroll, EMI/subsidy finance records, owner profitability reports, and CSV export.

## Setup and run

```powershell
# From OdooXFlux2026
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe seed.py
.\.venv\Scripts\python.exe run.py
```

Open `http://127.0.0.1:5000`.

## Demo accounts

| Role | Phone | Password |
| --- | --- | --- |
| Admin | `9999900001` | `admin123` |
| Operator | `9999900002` | `operator123` |
| Farmer | `9999900011` | `farmer123` |
| Mechanic | `9999900004` | `mechanic123` |

The second seeded operator is `9999900003` / `operator123`; the other seeded farmers are `9999900012` and `9999900013` / `farmer123`.
