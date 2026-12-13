# Saffron & Stone — Restaurant OS

A restaurant operations and billing web application built for a technical assessment. It includes a responsive React workspace, a FastAPI JSON API, authenticated admin sessions, and a relational SQLite database. Startup creates the schema and seeds repeatable Indian restaurant demo data.

## Features

- Admin sign-in with bcrypt password hashes, signed 12-hour JWTs, protected API routes, and logout.
- Live dashboard, order queue, restaurant revenue chart, best sellers, and recent transactions based on persisted orders.
- POS cart with menu categories, search, quantity controls, optional guest and table assignment, Cash/UPI/Card payments, configurable GST and discount, and rounded INR totals.
- Order status workflow, payment status, search/date/status filters, cancellation, unique invoice numbers, and downloadable PDF receipts.
- Menu, category, guest, dining table, inventory, and restaurant settings management.
- Sales date-range report, payment mix, tax and discount summaries, CSV export, and low-stock alerts.
- Responsive desktop/tablet/mobile layout and empty/loading/error states.

## Technology and architecture

- **Client:** React 18, TypeScript, Vite, React Router, Axios, Recharts, Lucide icons, and Tailwind utility build setup.
- **API:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, python-jose JWT, passlib bcrypt, and ReportLab.
- **Storage:** SQLite by default. Set `DATABASE_URL` to a PostgreSQL SQLAlchemy URL and install a PostgreSQL driver such as `psycopg[binary]` to use PostgreSQL.
- The client calls `/api`; a local Vite proxy is not required because the default API URL is `http://localhost:8000/api`. Set `VITE_API_URL` at frontend build time to target another API origin.
- SQLAlchemy models keep orders and line items relational. Each order is written in one database transaction; prices and totals use decimal arithmetic with half-up cent rounding. Product snapshots on order lines preserve receipt history if a menu item changes.

## Project structure

```text
src/                    React application and responsive styles
backend/app/main.py     API, SQLAlchemy models, seed data, invoice generation
backend/seed.py         Idempotent database seed command
backend/tests/           Billing calculation tests
Dockerfile               Frontend production image
backend/Dockerfile        API image
docker-compose.yml       Frontend/API deployment with persistent database volume
```

## Run locally

Requirements: Python 3.12+, Node.js 20+, npm.

1. Install API dependencies and start the API:

   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8000
   ```

   The API creates `backend/restaurant.db` and seeds it on first startup. API docs: <http://localhost:8000/docs>; health check: <http://localhost:8000/api/health>.

2. In another terminal, install and run the client from the project root:

   ```powershell
   npm install
   npm run dev
   ```

   Open <http://localhost:5173>.

Demo login:

```text
Email:    admin@restaurant.com
Password: Admin@123
```

## Environment configuration

Copy `backend/.env.example` to a private environment file or set variables in the host environment. The API reads:

| Variable | Purpose | Default |
|---|---|---|
| `JWT_SECRET` | Signing key for admin session tokens | Development-only value; replace before deployment |
| `DATABASE_URL` | SQLAlchemy database URL | SQLite file in `backend/restaurant.db` |
| `CORS_ORIGINS` | Comma-separated allowed browser origins | `*` for local demo |
| `PORT` | API listen port in container | `8000` |

The JWT has a development fallback so a new local checkout runs immediately. Never deploy with that fallback. The Docker Compose deployment requires `JWT_SECRET` explicitly. Set production `CORS_ORIGINS` to the exact public frontend origin(s), and use a durable database volume or managed PostgreSQL for production.

## Database and seed data

The schema contains users, categories, menu items, customers, restaurant tables, orders, order items, inventory items, and restaurant settings. Foreign keys connect order items to orders/menu items and orders to customers/tables. Important menu, invoice, order status, email, and creation-time lookup fields are indexed or unique.

Startup and `python seed.py` are safe to rerun: existing demo records are retained instead of inserted again. Seed includes one admin, seven categories, 27 menu items, ten tables, ten fictional guests, eight inventory ingredients, and restaurant invoice settings. Sample orders begin as real user activity so the dashboard starts empty and its totals remain truthful.

## API overview

All business endpoints require `Authorization: Bearer <token>` after `POST /api/auth/login`, except health and login. OpenAPI details are served at `/docs`.

| Area | Endpoints |
|---|---|
| Health/auth | `GET /api/health`, `POST /api/auth/login`, `GET /api/auth/me` |
| Dashboard | `GET /api/dashboard/stats`, `GET /api/dashboard/revenue?period=week\|month` |
| Menu/categories | `GET/POST /api/menu`, `PUT/DELETE /api/menu/{id}`, `GET/POST /api/categories` |
| Orders | `GET/POST /api/orders`, `GET /api/orders/{id}`, `PUT /api/orders/{id}/status?status=Ready`, `DELETE /api/orders/{id}` |
| Guests/tables | `GET/POST /api/customers`, `PUT /api/customers/{id}`, `GET/POST /api/tables`, `PUT/DELETE /api/tables/{id}` |
| Invoices | `GET /api/invoices`, `GET /api/invoices/{id}/pdf` |
| Inventory/settings | `GET/POST /api/inventory`, `PUT/DELETE /api/inventory/{id}`, `GET/PUT /api/settings` |
| Reports | `GET /api/reports/sales?start=YYYY-MM-DD&end=YYYY-MM-DD` |

List APIs support search and pagination/filter parameters where applicable. FastAPI returns validation errors as structured 422 responses, missing resources as 404, and authentication errors as 401.

## Billing behavior

`subtotal = Σ(unit price × quantity)`; `discount = min(requested discount, subtotal)`; `tax = round-half-up((subtotal − discount) × GST rate / 100, 2)`; `total = subtotal − discount + tax`. The API recomputes all amounts from submitted line items and bounds the discount. Menu-linked cart items are checked for availability. Cash, UPI and Card are the supported methods. A table must be available at checkout and is marked occupied in the same transaction; completing or cancelling the order releases it.

## Tests

```powershell
cd backend
pip install -r requirements.txt
pytest
```

Billing tests cover the requested ₹1,000/₹100/5% GST example, discount bounds, and half-up rounding. API behavior can also be explored interactively using the generated `/docs` interface.

## Production deployment

The root `Dockerfile` builds the static client and serves it through Nginx; `backend/Dockerfile` runs the API. `docker-compose.yml` wires them together and persists the SQLite database in a Docker volume.

```powershell
$env:JWT_SECRET = "use-a-long-random-secret-from-your-deployment-secret-store"
docker compose up --build -d
```

Open port 8080. Before public use, set a durable PostgreSQL `DATABASE_URL`, configure exact CORS/frontend origins, use HTTPS at the hosting edge, provide a strong secret, and configure backups. The application source is deployment-ready, but no public URL is included because this workspace has no hosting account or deployment credentials. Free-tier hosting availability and persistent database terms vary by provider.

## Known limitations

- Demo admin credentials are intentionally documented for assessment review; rotate the password or provision a new admin before production exposure.
- User and restaurant profile editing is designed for a single restaurant admin. User invites, fine-grained role permissions, password reset, audit history, and MFA are not included.
- Inventory levels and low-stock alerts are editable, but ingredient consumption is not yet mapped to menu recipes. No inventory usage ledger is claimed.
- Image upload is not implemented; the menu uses tasteful food illustrations as local placeholders.
- Tax rates are configurable at checkout and default GST in settings is exposed; order-level tax rates are not separately recorded in the order schema.
- PostgreSQL is supported through SQLAlchemy URL configuration but deployment-specific migrations are not yet included; schema initialization currently uses `create_all`.

#   S o f t w a r e - W e b - A p p l i c a t i o n  
 