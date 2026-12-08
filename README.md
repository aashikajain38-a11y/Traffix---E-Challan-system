# Traffic Violation & E-Challan Desk

A local coursework demonstration built with the existing HTML/CSS/vanilla-JavaScript interface, FastAPI, SQLAlchemy, Pydantic, and SQLite. It is not connected to a government service, vehicle-owner registry, or payment gateway. The suggested violation fines are sample values, not legal guidance.

## Features

- Automatic local demo Inspector identity; no account creation or sign-in is required.
- SQLite data persistence for inspectors, vehicles, challans, demo/manual payment records, and audit history.
- Challan create, read, update, and reasoned cancellation (records are retained, not physically deleted).
- Search, combined filters, date range, sorting, and pagination.
- Separate payment (`Pending` / `Paid`) and clearance (`Pending` / `Cleared`) status workflows.
- Public Citizen Dashboard lookup by registration number. It reveals only active challan information and never returns owner contact or identity information.
- Inspector dashboard totals, outstanding amounts, recent records, and violation counts from SQL data.
- Inspector-only audit history and CSV export.
- FastAPI documentation at `/docs`.

## Tables

| Table | Purpose |
|---|---|
| `users` | Inspector and Citizen accounts; stores password hashes, not passwords |
| `vehicles` | Normalized, unique vehicle registration numbers; no owner details |
| `challans` | Violation details, status, timestamps, cancellation details, and issuing Inspector |
| `payments` | Separate demo/manual payment records (not gateway-verified) |
| `audit_logs` | Actor, action, affected record, summary, and UTC timestamp |

SQLite foreign-key enforcement, uniqueness constraints, status checks, and indexes are enabled. Fine amounts are stored as integer paise and shown in whole rupees. The database is created automatically on startup and is never deleted by the application.

## Windows setup (PowerShell)

Open PowerShell in the project folder.

1. Check Python. Python 3.10 or newer is required:

   ```powershell
   py --version
   ```

2. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\.venv\Scripts\Activate.ps1
   ```

3. Install dependencies into that same environment:

   ```powershell
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   ```

4. Start the application:

   ```powershell
   python -m uvicorn app.main:app --reload
   ```

   Open **http://127.0.0.1:8000**. The Inspector Dashboard opens directly. The app creates a `Demo Inspector` identity automatically when it is missing. The API reference is at **http://127.0.0.1:8000/docs**.
   SQLite allows only one active writer. Close DB Browser for SQLite (and any other database tool with uncommitted changes) while the app is running; if a lock persists, stop Uvicorn with **Ctrl+C**, close the database tool, then start one Uvicorn server again.

5. Run automated tests in a separate PowerShell window (activate `.venv` there first):

   ```powershell
   .\.venv\Scripts\Activate.ps1
   python -m pytest -q
   ```

Stop the development server with **Ctrl+C**. Start it again with the same Uvicorn command; the database remains in `traffic_challans.db`.

## Inspector and Citizen workflows

### Inspector

1. Open the frontend. The default Inspector is already active.
2. The Dashboard reads counts, outstanding amount, violation distribution, and recent records from the database.
3. Issue a challan from **Issue Challan**. Its initial payment and clearance statuses are both Pending.
4. Use **All Challans** to search, filter by payment/clearance/record/violation/date, sort, page through results, view details, or edit a record.
5. **Record demo payment** adds a payment row and changes only payment status to Paid. It does not contact or verify a payment gateway.
6. **Clear challan** is a separate action allowed only after it is Paid. It changes clearance status; payment alone does not clear a challan.
7. **Cancel challan** requires a reason and retains the record with Cancelled status. Cancelled records do not count as active dashboard totals or appear in public vehicle lookup.

### Citizen Dashboard

Anyone can search a vehicle registration number without logging in. The public endpoint returns only challan number, violation, date, location, fine, payment status, clearance status, and outstanding total. It does not reveal vehicle-owner information. A registration number is not treated as proof of ownership.

### Audit history

Open **Audit history** to view create, edit, payment, clearance, and cancellation events. Use **Export CSV** to download up to the latest 10,000 events. Existing audit history is retained.

## API endpoints

| Method | Endpoint | Access |
|---|---|---|
| `GET` | `/api/demo/inspector` | Public local demo identity |
| `GET` | `/api/meta` | Public violation list and sample fine defaults |
| `GET` | `/api/public/vehicles/{registration}/challans` | Public, limited response |
| `GET` | `/api/challans` | Inspector; filters, sort, pagination |
| `POST` | `/api/challans` | Inspector + CSRF token |
| `GET` | `/api/challans/{id}` | Inspector |
| `PATCH` | `/api/challans/{id}` | Inspector + CSRF token |
| `POST` | `/api/challans/{id}/payments/demo` | Inspector + CSRF token |
| `PATCH` | `/api/challans/{id}/clearance` | Inspector + CSRF token |
| `POST` | `/api/challans/{id}/cancel` | Inspector + CSRF token; JSON body: `{"reason":"..."}` |
| `GET` | `/api/dashboard/stats` | Inspector |
| `GET` | `/api/audit` | Inspector |
| `GET` | `/api/audit/export.csv` | Inspector |

Inspector routes and mutations are open in this local demonstration mode and do not require a session or CSRF token. Input validation, database constraints, and readable API errors remain enabled. **Disabling authentication is unsafe for a publicly accessible or deployed application. Bind this demo to localhost only; do not expose it to a network or use it for real citizen data.**

## Backups and database configuration

For a simple local backup, stop Uvicorn first and copy the file:

```powershell
Copy-Item .\traffic_challans.db .\traffic_challans-backup.db
```

Set `DATABASE_URL` to a SQLAlchemy URL to change databases. For PostgreSQL, configure the database and credentials through the environment and install a PostgreSQL SQLAlchemy driver such as `psycopg[binary]`. Do not commit credentials. SQLite tables are created automatically with `create_all`; before evolving an already deployed schema, add and test Alembic migrations rather than relying on `create_all` to alter tables.

## Limitations and deployment checklist

- No owner identity verification, real payment gateway, government integration, SMS, or official penalty verification exists.
- Existing localStorage records from the old browser-only build are not imported automatically. The old storage file is no longer loaded or used; browser-stored sample entries are not the SQL database.
- The local demo server is for localhost use only. Before any deployment, restore authentication and add HTTPS, a production ASGI server, a managed database, tested migrations, encrypted/off-site backups, monitoring, rate limiting, a security review, and appropriate legal authorization/ownership verification.
- Add account lifecycle controls, operational policies, and regulatory review before storing real citizen data. Do not use real personal, payment, or government records in this coursework demo.
- Authentication is intentionally disabled for the local college demonstration. This is unsafe for any publicly accessible or deployed application; restore authentication and add appropriate security controls before deployment.
