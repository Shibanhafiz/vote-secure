# VoteSecure

VoteSecure is a Flask-based online voting application with a browser frontend, JWT authentication, email OTP verification, election management, anonymous vote receipts, audit logging, and SQLite/PostgreSQL database support.

## Requirements

- Python 3.10 or newer
- pip
- Optional SMTP service for real OTP email delivery

## Installation

### Windows

```powershell
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

### macOS/Linux

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
python app.py
```

Open `http://localhost:5000`.

The setup scripts `setup_and_run.bat` and `setup_and_run.sh` perform the virtual environment setup, dependency installation, `.env` creation, and application start automatically.

## Configuration

Copy `.env.example` to `.env` and replace placeholders locally. `.env` is ignored by Git and must never be committed.

Required values:

- `SECRET_KEY`: Flask application secret, at least 32 characters.
- `JWT_SECRET`: JWT signing secret, at least 32 characters.

Optional or deployment-specific values include:

- `DATABASE_URL`: defaults to SQLite; PostgreSQL connection strings are also supported.
- `ADMIN_NAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`: admin seed account. If omitted, no admin account is seeded.
- `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_FROM`: SMTP configuration.
- `FRONTEND_URL`: allowed CORS origin.
- `FLASK_ENV`, `FLASK_DEBUG`, `PORT`, and rate-limit settings.

For local development without SMTP credentials, OTP codes are printed to the application console.

Never place real credentials in `.env.example`, source code, commits, or public issue reports.

## Project Structure

```text
.
├── app.py                 # Flask application factory and startup
├── .env.example           # Placeholder configuration template
├── requirements.txt       # Python dependencies
├── README.md
├── SECURITY_REVIEW.md
├── setup_and_run.bat
├── setup_and_run.sh
├── models/
│   └── __init__.py        # SQLAlchemy models
├── routes/
│   ├── __init__.py
│   ├── auth.py            # Registration, OTP, login, logout
│   ├── elections.py       # Elections and voting
│   └── admin.py           # Admin users and audit endpoints
├── utils/
│   └── __init__.py        # Validation, JWT, OTP, email, PDF helpers
├── static/
│   └── index.html         # Browser frontend
└── tests/
    └── test_app.py        # Automated application tests
```

## Running Tests

```bash
python -m pip install -r requirements.txt
python -m pytest
```

Tests use an isolated in-memory SQLite database and do not require `.env` real credentials.

## API Overview

### Authentication

- `POST /api/auth/register`
- `POST /api/auth/verify-otp`
- `POST /api/auth/resend-otp`
- `POST /api/auth/login`
- `GET /api/auth/me`
- `POST /api/auth/logout`

### Elections

- `GET /api/elections/`
- `GET /api/elections/<id>`
- `POST /api/elections/<id>/vote`
- `GET /api/elections/my-votes`
- `GET /api/elections/ledger`
- `POST /api/elections/verify-receipt`

### Admin

- `POST /api/elections/admin/create`
- `POST /api/elections/admin/<id>/update`
- `POST /api/elections/admin/<id>/add-candidate`
- `DELETE /api/elections/admin/<id>/remove-candidate/<cid>`
- `GET /api/admin/users`
- `POST /api/admin/users/<id>/unlock`
- `GET /api/admin/audit-log`
- `GET /api/admin/audit-log/export-csv`
- `GET /api/admin/results/export-pdf`
- `GET /api/admin/stats`

## Database

SQLite is the default local database. A PostgreSQL-compatible URL can be supplied through `DATABASE_URL` for deployments that support it. Do not commit a database file or a database containing real voter data.

## Security Notes

- Passwords are hashed with bcrypt.
- JWT sessions expire after one hour.
- OTP values are stored as SHA-256 hashes and expire after ten minutes.
- The database has a unique `(voter_id, election_id)` vote constraint.
- Authentication and public endpoints use configurable rate limits.
- Audit entries record application actions, timestamps, and IP values.

These measures describe implemented controls; they do not by themselves constitute an independent security certification or guarantee.

## Deployment

Set the required environment variables in the deployment platform, not in repository files. Use HTTPS, a persistent production database, generated secrets unique to the environment, and an SMTP provider for production OTP delivery. The application is intended to require platform-specific operational configuration before production use.
