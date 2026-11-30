# VoteSecure Security Review

## Rate limiting

- Authentication routes use configurable per-IP limits through Flask-Limiter and additional in-app checks.
- Login also uses configurable per-account limits and exponential backoff.
- Public election/ledger endpoints use moderate configurable limits.
- Authenticated voter/admin actions use looser configurable limits.

Configure thresholds in `.env`; see `.env.example`.

## Input validation

All JSON payloads are validated against strict schemas before database access. Unknown fields, wrong types, invalid formats, overlong strings, invalid UUIDs, invalid enum values, and malformed receipt hashes are rejected.

## Secrets

No secrets are required in frontend code. Runtime secrets are loaded from `.env`:

- `SECRET_KEY`
- `JWT_SECRET`
- `ADMIN_EMAIL`
- `ADMIN_PASSWORD`
- SMTP credentials, if email sending is enabled

`.gitignore` excludes `.env`, local databases, virtualenvs, bytecode, and audit output.

## Dependency audit

Local checks completed:

- `pip check`: no broken requirements found.

Blocked check:

- `pip-audit` could not be installed or run because outbound package/index access is blocked in this environment (`WinError 10013`). Run this on a machine with network access:

```powershell
.\venv\Scripts\python.exe -m pip install pip-audit
.\venv\Scripts\python.exe -m pip_audit -r requirements.txt
```

## Error handling

Unexpected server errors return generic JSON and are logged server-side. Authentication failures avoid revealing whether an account exists or how many attempts remain.

## File uploads

No file upload functionality was found (`request.files`, multipart forms, or file inputs are absent), so upload validation/storage/execution risk is not currently applicable.
