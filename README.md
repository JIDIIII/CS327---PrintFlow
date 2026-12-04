# PrintFlow

PrintFlow is a Django order-management app for a single printing shop. It tracks customers, print services, production orders, status history, payments, deadlines, and date-range reports.

## Run locally

From the project directory:

```bash
cd app
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. Local development uses SQLite at `app/db.sqlite3` by default. Copy `app/.env.example` to `app/.env` only if you need to change the defaults or connect a PostgreSQL database. Never commit `.env` or production credentials.

## Configuration

- `PRINTFLOW_TIME_ZONE` defaults to `Asia/Manila`.
- `PRINTFLOW_DUE_SOON_DAYS` sets the dashboard deadline window and defaults to `7`.
- `DATABASE_URL` is optional for local SQLite. Set it to a PostgreSQL connection URL to use PostgreSQL.
- `DJANGO_DEBUG` defaults to `1` for local development. Set it to `0` for deployment and provide a private `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`.

The initial release is designed for one shop. All authenticated shop users share the same customer, order, service, and payment records.

## Verify

Run the automated suite with SQLite even if a local `.env` contains a remote database URL:

```bash
cd app
DATABASE_URL= python manage.py test
DATABASE_URL= python manage.py check
DATABASE_URL= python manage.py makemigrations --check --dry-run
```

## Main areas

- `/dashboard/` — shop totals, overdue work, and deadlines due soon
- `/customers/` — customer records and order activity
- `/orders/` — searchable production list, combined filters, and order history
- `/services/` — service catalog and unit prices
- `/payments/` — payment history, date filters, and audited payment edits
- `/reports/` — order and payment summaries for a selected period
- `/admin/` — Django administration for staff accounts
