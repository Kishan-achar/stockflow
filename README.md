# StockFlow — multi-tenant inventory management

Django 5 + DRF + SimpleJWT + PostgreSQL backend, React (Vite) frontend.
Companies sign up independently; every row of business data belongs to exactly one company.

## Quick start (Docker)

```bash
cp .env.example .env
docker compose up --build
```

| Service  | URL                              |
|----------|----------------------------------|
| Frontend | http://localhost:3000            |
| API      | http://localhost:8000/api/v1/    |
| API docs | http://localhost:8000/api/docs/  |

The backend container runs `migrate` and `seed_demo` on start (idempotent).

**Demo tenant "Acme Traders"** (password `Demo@12345`):
`admin@acme.test` · `manager@acme.test` · `staff@acme.test`

## Run without Docker

```bash
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgres://user:pass@localhost:5432/stockflow   # omit => SQLite
python manage.py migrate && python manage.py seed_demo
python manage.py runserver

cd frontend && npm install && npm run dev        # VITE_API_URL defaults to http://localhost:8000/api/v1
```

Tests / lint: `cd backend && pytest && ruff check .` · `cd frontend && npm run lint`

## Architecture

```
backend/
  config/            settings, root urls (/api/v1/, /api/docs/)
  apps/core/         tenancy mixin, role permission, error envelope, pagination
  apps/accounts/     Company, User, Invite, auth + user/invite/company endpoints
  apps/audit/        AuditLog model + read-only admin endpoint
  apps/inventory/    Product, Warehouse, Supplier, StockLevel, StockMovement,
                     services.py (the ONLY place stock changes), reports, seed, tests
frontend/src/        api.js (fetch + transparent refresh), auth.jsx, hooks.jsx, pages/
```

### Tenant isolation (3 layers)
1. **Queryset**: `TenantQuerySetMixin.get_queryset()` filters `company_id = request.user.company_id` on every viewset, so a cross-tenant object ID is a **404**, not a 403 (no existence leak). Reports/dashboard filter the same way.
2. **Input**: `TenantPrimaryKeyRelatedField` restricts every FK accepted in a payload (product, warehouse, supplier) to the caller's company — you cannot *reference* another tenant's rows when writing. `company` is never a writable field; it is set from the token's user.
3. **Permission**: `RolePermission` requires an active user with a company, checks the role per HTTP method, and `has_object_permission` re-checks `obj.company_id`. Unique constraints are per-company (`UniqueConstraint(company, sku)`), so SKUs can repeat across tenants.

The user's **role and `is_active` are read from the DB on each request**, not trusted from the JWT, so demotion/deactivation is effective immediately (not after the 15-min access-token expiry).

### Roles
| | Admin | Manager | Staff |
|---|---|---|---|
| Users / invites / company settings / audit log | ✔ | – | – |
| Products, warehouses, suppliers (write) | ✔ | ✔ | read only |
| Movements | all types | all types | PURCHASE_IN, SALE_OUT, RETURN |
| Reports, stock value | ✔ | ✔ | – (dashboard hides value) |

### Stock model — why a denormalised `StockLevel`
I chose **`StockLevel` (product × warehouse) updated in the same transaction as the ledger row**, rather than summing the ledger on every read.
- Reads (product list, low-stock, valuation, dashboard) become a cheap indexed join instead of aggregating an ever-growing ledger.
- Row locks give us a natural place to enforce "no negative stock" under concurrency.
- Cost: two sources of truth must stay consistent. Mitigated by (a) one write path, `services.record_movement`, (b) one DB transaction, (c) the ledger being append-only (no update/delete route, model `save`/`delete` raise), so balances can always be re-derived/audited from the ledger.

`record_movement` (single `transaction.atomic`): lock product row → lock/create StockLevel rows in pk order → check negative-stock rule → apply deltas → update average cost → insert ledger row + audit row. Any exception rolls back everything, which is what makes **transfers atomic**. Locking the product row first serialises concurrent movements of the same product, so there are no deadlocks and the average-cost update is race-free.

### Movement semantics
| Type | from | to | Notes |
|---|---|---|---|
| PURCHASE_IN | – | ✔ | `unit_cost` required, optional supplier; updates average cost |
| SALE_OUT | ✔ | – | recorded at current average cost |
| RETURN | – | ✔ | customer return, at current average cost |
| TRANSFER | ✔ | ✔ | must differ; average cost unchanged |
| ADJUSTMENT | one of | one of | `from` = decrease, `to` = increase (stock-take corrections) |

Negative stock is rejected unless the company's `allow_negative_stock` setting is on (Admin toggles it in Users → Company settings).

### Valuation: weighted average cost
Moving average **per product across the company** (not per warehouse). On PURCHASE_IN:
`new_avg = (on_hand × avg + qty × cost) / (on_hand + qty)`; if on-hand ≤ 0 the new cost replaces the average. Sales/transfers don't change it. Valuation = Σ(total qty × avg_cost).

### Auth
JWT (SimpleJWT): 15-min access, 7-day refresh, rotation + blacklist (a used refresh token can't be replayed), `/auth/logout/` blacklists. Auth endpoints (`signup`, `login`, `refresh`, `accept-invite`) use `ScopedRateThrottle` (`AUTH_THROTTLE_RATE`, default 10/min).
Invites: Admin creates an invite → a random 256-bit token is returned **once** and logged to the server console (`INVITE LINK …`); only its SHA-256 is stored; 7-day expiry, single use.

### API
All under `/api/v1/`; OpenAPI at `/api/docs/` (schema at `/api/schema/`).

| Area | Endpoints |
|---|---|
| Auth | `POST auth/signup/ login/ refresh/ logout/ accept-invite/`, `GET auth/me/` |
| Admin | `users/` (list, patch role/is_active), `invites/` (list, create, delete), `company/` (get, patch), `audit-logs/` |
| Catalog | `products/`, `warehouses/`, `suppliers/` (CRUD; no DELETE for products/warehouses — deactivate instead) |
| Stock | `movements/` (create, list, retrieve only), `stock-levels/` (read-only) |
| Reports | `dashboard/`, `reports/stock-summary/ low-stock/ valuation/ movements/` |

List endpoints support `?page=&page_size=`, `?search=`, `?ordering=`, and django-filter fields (e.g. `products/?low_stock=true&category=Apparel`, `movements/?type=SALE_OUT&type=TRANSFER&date_from=2026-01-01&date_to=2026-12-31&warehouse=1`).
Errors are always `{"error": {"code", "message", "details"}}`.

### Frontend ↔ backend
`src/api.js` stores `{access, refresh, user}` in `localStorage`, adds the Bearer header, and on a 401 performs **one** de-duplicated refresh then retries the original request; if refresh fails it logs out. The UI hides what a role can't do (`auth.jsx → can`), but the backend is the authority. Every page has loading / empty / error states; layout collapses for tablet widths.

## Tests (34)
`backend/apps/inventory/tests/` — tenant isolation (cross-tenant read/modify → 404, cross-tenant FK in payload → 400, scoped lists/reports/audit), transfer atomicity (insufficient stock **and** a simulated failure after both balances were updated), negative stock rejection/override, role permissions per endpoint, weighted-average maths, low-stock (`<=` on cross-warehouse total), ledger immutability, auth/signup/refresh-rotation/rate-limit, invite flow.

## Trade-offs / skipped
- **Tokens in `localStorage`**: simple, but readable by XSS. With more time: httpOnly refresh cookie + in-memory access token.
- **One email = one company** (global unique email). Multi-company membership would need a `Membership` table.
- **Average cost is per product, company-wide**, not per warehouse; transfers carry the average.
- **Quantities are `Decimal(14,3)`** to support kg/litres; money is `Decimal(14,4)`.
- **Invite emails are logged**, not sent (allowed by the brief).
- No hard-delete of products/warehouses (ledger references them); deactivate instead.
- Frontend is React + Vite (allowed), not Next.js; no SSR needed for an authenticated app.
- Not done (bonus): CSV import/export, SSE notifications, barcode scanner input, subscription tiers, Celery snapshots. The `Product.barcode` field is in place for a scanner (a USB scanner types into any input, so the product select could simply be searchable by barcode).
- Concurrency: row locking is exercised on Postgres; the unit tests run on SQLite (where `select_for_update` is a no-op), so there is no concurrent-writer test yet. With more time I'd add a threaded test on Postgres in CI.
- Audit log covers movements, user/role changes, invites, company settings, signup — not product/warehouse edits.
- Seed data is the only way to get a demo tenant; there is no snapshot of valuation over time.
