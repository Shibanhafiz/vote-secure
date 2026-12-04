<div align="center">

# VoteSecure

**A Flask-based online voting application with JWT authentication, email OTP verification, and anonymous vote receipts.**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-backend-000000?logo=flask&logoColor=white)
![Database](https://img.shields.io/badge/Database-SQLite%20%7C%20PostgreSQL-4169E1)

[Overview](#overview) •
[Key Features](#key-features) •
[Technology Stack](#technology-stack) •
[Architecture](#system-architecture) •
[Getting Started](#getting-started) •
[API Reference](#api-reference) •
[Testing](#testing) •
[Limitations](#limitations)

</div>

---

## Overview

VoteSecure is a browser-based online voting system built on Flask. It handles voter registration with email OTP verification, JWT-based sessions, election and candidate management, vote casting with anonymous receipts, and an audit log of application actions. It supports SQLite out of the box and can be pointed at a PostgreSQL database through a connection string.

It is intended for small to mid-scale election scenarios (club, organization, or classroom voting, for example) where a self-hosted, auditable voting flow is useful, rather than as a certified or production-hardened voting platform — see [Limitations](#limitations).

## Key Features

- **Email OTP verification** — registration is confirmed via a one-time passcode; OTPs are stored as SHA-256 hashes and expire after ten minutes. In local development without SMTP configured, OTPs are printed to the console instead of emailed.
- **JWT-based authentication** — sessions are issued as JWTs that expire after one hour; passwords are hashed with bcrypt.
- **Election and candidate management** — admins can create and update elections and add or remove candidates.
- **One-vote-per-election enforcement** — a unique `(voter_id, election_id)` database constraint prevents duplicate voting.
- **Anonymous vote receipts** — voters receive a receipt they can later verify without exposing who they voted for.
- **Audit logging** — application actions, timestamps, and IP values are recorded and exportable by admins (CSV).
- **Admin reporting** — user management, audit log export, and PDF export of election results.
- **Configurable rate limiting** — on authentication and public endpoints.

## Application Modules

| Module | Responsibility |
|---|---|
| `app.py` | Flask application factory and startup |
| `models/__init__.py` | SQLAlchemy models |
| `routes/auth.py` | Registration, OTP verification/resend, login, logout |
| `routes/elections.py` | Election listing, voting, vote ledger, receipt verification |
| `routes/admin.py` | Admin: election management, user administration, audit log |
| `utils/__init__.py` | Validation, JWT handling, OTP generation, email delivery, PDF export helpers |
| `static/index.html` | Browser frontend |
| `tests/test_app.py` | Automated application tests |

## Technology Stack

**Backend**
- Python 3.10+
- Flask

**Database**
- SQLite (default, local)
- PostgreSQL (optional, via `DATABASE_URL`)

**Authentication & Security**
- JWT (session tokens, 1-hour expiry)
- bcrypt (password hashing)
- Email OTP (SHA-256 hashed, 10-minute expiry)

**Frontend**
- Static HTML browser frontend (`static/index.html`)

**Development & Operations**
- pytest (automated tests, in-memory SQLite)
- Shell/Batch setup scripts (`setup_and_run.sh`, `setup_and_run.bat`)

> Based on the repository's reported language breakdown: Python 69.3%, HTML 26.9%, Shell 2.4%, Batchfile 1.4%.

## System Architecture

```mermaid
flowchart TD
    U[Voter / Admin Browser] --> F[Static Frontend - index.html]
    F --> A[Flask Application - app.py]
    A --> AUTH[Auth Routes - routes/auth.py]
    A --> ELEC[Election Routes - routes/elections.py]
    A --> ADMIN[Admin Routes - routes/admin.py]
    AUTH --> DB[(SQLite / PostgreSQL)]
    ELEC --> DB
    ADMIN --> DB
    AUTH --> MAIL[SMTP Service - OTP Email]
```

The frontend communicates with the Flask backend over its `/api` routes. Authentication, election/voting, and admin concerns are separated into dedicated route modules, all backed by the same SQLAlchemy models and database.

## Application Workflow

**Registration and login**

```mermaid
flowchart TD
    A[Register] --> B[OTP generated and hashed]
    B --> C{SMTP configured?}
    C -->|Yes| D[OTP emailed to user]
    C -->|No| E[OTP printed to console]
    D --> F[Verify OTP]
    E --> F
    F --> G[Login]
    G --> H[JWT issued, valid 1 hour]
```

**Voting**

```mermaid
flowchart TD
    A[List elections] --> B[Select election]
    B --> C[Cast vote]
    C --> D{Unique voter_id + election_id?}
    D -->|Already voted| E[Rejected]
    D -->|First vote| F[Vote recorded]
    F --> G[Anonymous receipt issued]
    G --> H[Verify receipt later]
```

## Database Design

> The entities and relationships below are inferred from the documented API endpoints and route structure in the existing README; they have not been verified against the actual SQLAlchemy models (`models/__init__.py`) since the source file wasn't available at generation time.

```mermaid
erDiagram
    USER ||--o{ VOTE : casts
    ELECTION ||--o{ CANDIDATE : has
    ELECTION ||--o{ VOTE : receives
    CANDIDATE ||--o{ VOTE : receives
    USER ||--o{ AUDIT_LOG : generates
```

Key constraint: a unique `(voter_id, election_id)` pair prevents a user from voting more than once in the same election.

## API Reference

### Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Register a new voter |
| POST | `/api/auth/verify-otp` | Verify the emailed/console OTP |
| POST | `/api/auth/resend-otp` | Resend a new OTP |
| POST | `/api/auth/login` | Log in and receive a JWT |
| GET | `/api/auth/me` | Get the current authenticated user |
| POST | `/api/auth/logout` | Log out |

### Elections

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/elections/` | List elections |
| GET | `/api/elections/<id>` | Get a single election |
| POST | `/api/elections/<id>/vote` | Cast a vote in an election |
| GET | `/api/elections/my-votes` | List the current user's votes |
| GET | `/api/elections/ledger` | View the vote ledger |
| POST | `/api/elections/verify-receipt` | Verify an anonymous vote receipt |

### Admin

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/elections/admin/create` | Create an election |
| POST | `/api/elections/admin/<id>/update` | Update an election |
| POST | `/api/elections/admin/<id>/add-candidate` | Add a candidate |
| DELETE | `/api/elections/admin/<id>/remove-candidate/<cid>` | Remove a candidate |
| GET | `/api/admin/users` | List users |
| POST | `/api/admin/users/<id>/unlock` | Unlock a locked user account |
| GET | `/api/admin/audit-log` | View the audit log |
| GET | `/api/admin/audit-log/export-csv` | Export the audit log as CSV |
| GET | `/api/admin/results/export-pdf` | Export election results as PDF |
| GET | `/api/admin/stats` | Get admin statistics |

> Request/response body schemas aren't documented in the source material available, so they're omitted here rather than guessed. See `routes/` for exact payloads.

## Project Structure

```text
.
├── app.py                 # Flask application factory and startup
├── .env.example            # Placeholder configuration template
├── requirements.txt         # Python dependencies
├── README.md
├── SECURITY_REVIEW.md
├── setup_and_run.bat
├── setup_and_run.sh
├── models/
│   └── __init__.py         # SQLAlchemy models
├── routes/
│   ├── __init__.py
│   ├── auth.py              # Registration, OTP, login, logout
│   ├── elections.py         # Elections and voting
│   └── admin.py              # Admin users and audit endpoints
├── utils/
│   └── __init__.py          # Validation, JWT, OTP, email, PDF helpers
├── static/
│   └── index.html            # Browser frontend
└── tests/
    └── test_app.py           # Automated application tests
```

## Getting Started

### Prerequisites

- Python 3.10 or newer
- pip
- (Optional) an SMTP service, for real OTP email delivery

### Installation — Windows

```bash
git clone https://github.com/Shibanhafiz/vote-secure.git
cd vote-secure
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

### Installation — macOS/Linux

```bash
git clone https://github.com/Shibanhafiz/vote-secure.git
cd vote-secure
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
python app.py
```

Then open `http://localhost:5000`.

The scripts `setup_and_run.bat` (Windows) and `setup_and_run.sh` (macOS/Linux) automate the virtual environment setup, dependency installation, `.env` creation, and application start.

## Environment Variables

Copy `.env.example` to `.env` and fill in real values locally. `.env` is git-ignored and must never be committed.

**Required**

```env
SECRET_KEY=your_32_plus_character_flask_secret
JWT_SECRET=your_32_plus_character_jwt_secret
```

**Optional / deployment-specific**

```env
DATABASE_URL=sqlite:///path/to/db   # or a PostgreSQL connection string
ADMIN_NAME=
ADMIN_EMAIL=
ADMIN_PASSWORD=
MAIL_SERVER=
MAIL_PORT=
MAIL_USERNAME=
MAIL_PASSWORD=
MAIL_FROM=
FRONTEND_URL=                        # allowed CORS origin
FLASK_ENV=
FLASK_DEBUG=
PORT=
```

If `ADMIN_NAME` / `ADMIN_EMAIL` / `ADMIN_PASSWORD` are omitted, no admin account is seeded. Rate-limit settings are also configurable but not individually listed in the source documentation.

Never place real credentials in `.env.example`, source code, commits, or public issue reports.

## Available Scripts

| Script | Purpose |
|---|---|
| `setup_and_run.bat` | Windows: sets up venv, installs dependencies, creates `.env`, runs the app |
| `setup_and_run.sh` | macOS/Linux: same, for Unix shells |
| `python app.py` | Run the Flask application directly |
| `python -m pytest` | Run the automated test suite |

## Testing

```bash
python -m pip install -r requirements.txt
python -m pytest
```

Tests run against an isolated in-memory SQLite database and don't require real `.env` credentials.

## Deployment

- Set required environment variables in the deployment platform itself, not in repository files.
- Use HTTPS in production.
- Use a persistent production database (PostgreSQL via `DATABASE_URL` rather than local SQLite).
- Generate secrets (`SECRET_KEY`, `JWT_SECRET`) uniquely per environment.
- Configure a real SMTP provider for production OTP delivery.

The application expects platform-specific operational configuration before production use — it isn't deployment-ready out of the box.

## Security Notes

- Passwords are hashed with bcrypt.
- JWT sessions expire after one hour.
- OTP values are stored as SHA-256 hashes and expire after ten minutes.
- A unique `(voter_id, election_id)` constraint prevents duplicate votes.
- Authentication and public endpoints use configurable rate limits.
- Audit entries record application actions, timestamps, and IP values.

These are implemented controls, not an independent security certification or a guarantee of production security. See `SECURITY_REVIEW.md` in the repository for further detail.

## Limitations

- No license file/badge is documented in the source material — confirm licensing terms directly with the repository before reuse.
- No screenshots or UI preview are included; none were available in the source material.
- Exact request/response payload schemas for the API aren't documented here — refer to `routes/` in the source for precise contracts.
- The database design above is inferred from the documented routes and constraints, not verified against the actual SQLAlchemy models.
- No CI/build pipeline configuration was identified in the available material, so no build badge is included.
- The project currently has a single listed contributor and no published releases or packages.

## Future Improvements

*(Suggestions below are not implemented — they're realistic next steps given the current feature set.)*

- Role-based permissions beyond a single admin/voter split, if multi-tier moderation is needed.
- Automated CI (lint/test on push) to support a build-status badge.
- Expanded automated test coverage for the admin and election-management routes.

## Author

- GitHub: [@shaxa1224](https://github.com/shaxa1224)

## Repository

[github.com/Shibanhafiz/vote-secure](https://github.com/Shibanhafiz/vote-secure.git)
