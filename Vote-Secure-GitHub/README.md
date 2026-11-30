# VoteSecure — Flask Backend

A fully functional online voting system with Python/Flask backend, SQLite database,

---

## Quick Start

### Windows
Double-click `setup_and_run.bat`

### Mac / Linux
```bash
chmod +x setup_and_run.sh
./setup_and_run.sh
```

Then open **http://localhost:5000** in your browser.

---

## Project Structure

```
votesecure_flask/
├── app.py                  # Main Flask app, DB init, seed data
├── requirements.txt        # All Python dependencies
├── .env.example            # Configuration template
├── .env                    # Your actual config (created on first run)
│
├── models/
│   └── __init__.py         # SQLAlchemy models (User, Election, Vote, etc.)
│
├── routes/
│   ├── elections.py        # Election CRUD, voting, ledger
│   └── admin.py            # Admin panel, audit log, PDF/CSV export
│
├── utils/
│   └── __init__.py         # bcrypt, JWT, OTP, email, PDF export
│
└── static/
    └── index.html          # Your VoteSecure frontend (served by Flask)
```

---

## API Endpoints

### Auth
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/register` | Register new voter |
| POST | `/api/auth/verify-otp` | Verify email OTP |
| POST | `/api/auth/resend-otp` | Resend OTP |
| POST | `/api/auth/login` | Password login → JWT token |
| GET  | `/api/auth/me` | Get current user |
| POST | `/api/auth/logout` | Logout |

### Elections
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET  | `/api/elections/` | List all elections |
| GET  | `/api/elections/<id>` | Get single election |
| POST | `/api/elections/<id>/vote` | Cast vote (authenticated) |
| GET  | `/api/elections/my-votes` | My vote receipts |
| GET  | `/api/elections/ledger` | Anonymous vote ledger |
| POST | `/api/elections/verify-receipt` | Verify a receipt hash |

### Admin (requires admin JWT)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/elections/admin/create` | Create election |
| POST | `/api/elections/admin/<id>/update` | Update election |
| POST | `/api/elections/admin/<id>/add-candidate` | Add candidate |
| DELETE | `/api/elections/admin/<id>/remove-candidate/<cid>` | Remove candidate |
| GET  | `/api/admin/users` | All registered voters |
| POST | `/api/admin/users/<id>/unlock` | Unlock account |
| GET  | `/api/admin/audit-log` | Audit log (filterable) |
| GET  | `/api/admin/audit-log/export-csv` | Download CSV |
| GET  | `/api/admin/results/export-pdf` | Download PDF report |
| GET  | `/api/admin/stats` | System statistics |

---

## Security Features

| Feature | Implementation |
|---------|---------------|
| Password hashing | bcrypt (rounds=12) |
| Session tokens | JWT (1 hour expiry) |
| Email verification | SHA-256 hashed OTP, 10 min expiry |
| Vote storage | SHA-256 receipt hash, anonymous |
| No duplicate votes | DB unique constraint (voter_id, election_id) |
| Account lockout | 3 failed attempts → 15 min lockout |
| Rate limiting | Flask-Limiter (10 req/min on auth) |
| Audit trail | Every action logged with IP + timestamp |

---

## Environment Variables (.env)

```
SECRET_KEY=your_flask_secret          # Random 64-char string
JWT_SECRET=your_jwt_secret            # Random 64-char string
DATABASE_URL=sqlite:///votesecure.db  # SQLite (or postgresql://...)
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USERNAME=your@gmail.com
MAIL_PASSWORD=your_app_password       # Gmail App Password
MAIL_FROM=VoteSecure <your@gmail.com>
ADMIN_EMAIL=your_admin_email@example.com
ADMIN_PASSWORD=choose_a_strong_unique_admin_password
FLASK_ENV=development
```

### Setting Up Gmail for OTP Emails
1. Go to Google Account → Security → 2-Step Verification (enable it)
2. Go to App Passwords → Generate a password for "Mail"
3. Paste it into `MAIL_PASSWORD` in your `.env`

---

## Deploying to PythonAnywhere (Free Hosting)

1. Sign up at **pythonanywhere.com** (free tier available)
2. Upload your project folder via Files tab
3. Open a Bash console and run:
   ```bash
   pip3 install --user -r requirements.txt
   ```
4. Go to **Web** tab → Add a new web app → Flask → Python 3.10
5. Set the source directory to your project folder
6. Set the WSGI file to point to `app.create_app()`
7. Add your environment variables in the Web tab
8. Click Reload

Your app will be live at `yourusername.pythonanywhere.com`

---

## Deploying to Railway (Recommended)

1. Push this folder to a GitHub repository
2. Go to **railway.app** → New Project → Deploy from GitHub
3. Add environment variables in Railway dashboard
4. For PostgreSQL: add a Postgres plugin, Railway auto-sets `DATABASE_URL`
5. Done — Railway auto-deploys on every git push

---

## Tech Stack (Matches Project Spec)

| Requirement | Implementation |
|-------------|---------------|
| Python 3.10+ | ✅ |
| Flask | ✅ Flask 3.0 |
| SQLite / MySQL | ✅ SQLite default, PostgreSQL supported |
| HTML + Bootstrap | ✅ Custom HTML frontend |
| bcrypt | ✅ bcrypt library |
| JWT sessions | ✅ PyJWT |
| SHA-256 vote hashing | ✅ hashlib |
| OTP email | ✅ smtplib |
| Audit log | ✅ SQLite table |
| PDF export | ✅ reportlab |
| CSV export | ✅ Python csv module |
