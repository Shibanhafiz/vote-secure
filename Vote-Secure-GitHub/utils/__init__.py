import hashlib, secrets, json, smtplib, os, io, re, time, logging
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import bcrypt
import jwt

RATE_BUCKETS = {}
ACCOUNT_BACKOFFS = {}


# Reads an integer setting from the environment with sane bounds.
def env_int(name: str, default: int, min_value: int = 1, max_value: int = 86400) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default
    return max(min_value, min(max_value, value))


# Validates a JSON object against a strict schema and returns normalized data.
def validate_json(data, schema: dict):
    if not isinstance(data, dict):
        return None, 'Invalid JSON body.'
    unknown = set(data.keys()) - set(schema.keys())
    if unknown:
        return None, f'Unexpected field: {sorted(unknown)[0]}.'
    out = {}
    for field, rules in schema.items():
        required = rules.get('required', False)
        if field not in data:
            if required:
                return None, f'{field} is required.'
            continue
        value = data[field]
        typ = rules.get('type')
        if typ == 'str':
            if not isinstance(value, str):
                return None, f'{field} must be a string.'
            value = value.strip() if rules.get('trim', True) else value
            if rules.get('lower'):
                value = value.lower()
            if len(value) < rules.get('min', 0):
                return None, f'{field} is too short.'
            if len(value) > rules.get('max', 10000):
                return None, f'{field} is too long.'
            pattern = rules.get('pattern')
            if pattern and not re.fullmatch(pattern, value):
                return None, f'{field} has invalid format.'
            enum = rules.get('enum')
            if enum and value not in enum:
                return None, f'{field} has invalid value.'
        elif typ == 'list':
            if not isinstance(value, list):
                return None, f'{field} must be a list.'
            if len(value) < rules.get('min', 0):
                return None, f'{field} has too few items.'
            if len(value) > rules.get('max', 1000):
                return None, f'{field} has too many items.'
            item_schema = rules.get('items')
            if item_schema:
                items = []
                for item in value:
                    checked, err = validate_json(item, item_schema)
                    if err:
                        return None, f'{field} item error: {err}'
                    items.append(checked)
                value = items
        else:
            return None, f'{field} has unsupported validator type.'
        out[field] = value
    return out, None


# Applies a sliding-window in-memory rate limit for a key.
def check_rate_limit(scope: str, key: str, limit: int, window_seconds: int):
    now = time.time()
    bucket_key = f'{scope}:{key}'
    events = [ts for ts in RATE_BUCKETS.get(bucket_key, []) if now - ts < window_seconds]
    if len(events) >= limit:
        retry_after = max(1, int(window_seconds - (now - events[0])))
        RATE_BUCKETS[bucket_key] = events
        return False, retry_after
    events.append(now)
    RATE_BUCKETS[bucket_key] = events
    return True, 0


# Returns the remaining exponential login backoff delay for an account.
def get_account_backoff(email: str) -> int:
    state = ACCOUNT_BACKOFFS.get(email.lower())
    if not state:
        return 0
    remaining = int(state.get('until', 0) - time.time())
    return max(0, remaining)


# Records a failed account login and calculates the next exponential backoff.
def record_account_failure(email: str) -> int:
    email = email.lower()
    state = ACCOUNT_BACKOFFS.get(email, {'count': 0, 'until': 0})
    state['count'] = int(state.get('count', 0)) + 1
    threshold = env_int('AUTH_ACCOUNT_BACKOFF_AFTER', 3, 1, 100)
    base = env_int('AUTH_ACCOUNT_BACKOFF_BASE_SECONDS', 30, 1, 3600)
    max_delay = env_int('AUTH_ACCOUNT_BACKOFF_MAX_SECONDS', 900, 1, 86400)
    delay = 0
    if state['count'] >= threshold:
        delay = min(max_delay, base * (2 ** (state['count'] - threshold)))
        state['until'] = time.time() + delay
    ACCOUNT_BACKOFFS[email] = state
    return delay


# Clears account backoff state after a successful login.
def reset_account_backoff(email: str):
    ACCOUNT_BACKOFFS.pop(email.lower(), None)


# ── Password hashing ────────────────────────────────────────────────
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()

def check_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


# ── OTP ─────────────────────────────────────────────────────────────
def generate_otp() -> str:
    return str(secrets.randbelow(900000) + 100000)

def hash_otp(otp: str) -> str:
    return hashlib.sha256(otp.encode()).hexdigest()


# ── Vote receipt ─────────────────────────────────────────────────────
def generate_receipt(voter_id: str, candidate_id: str, election_id: str) -> str:
    salt = secrets.token_hex(16)
    raw = f"{voter_id}|{candidate_id}|{election_id}|{salt}|{datetime.utcnow().isoformat()}"
    return hashlib.sha256(raw.encode()).hexdigest()


# ── JWT ──────────────────────────────────────────────────────────────
def create_token(user_id: str, role: str, email: str) -> str:
    payload = {
        'userId': user_id,
        'role': role,
        'email': email,
        'exp': datetime.utcnow() + timedelta(hours=1),
        'iat': datetime.utcnow(),
    }
    secret = os.getenv('JWT_SECRET')
    if not secret:
        raise RuntimeError('JWT_SECRET is required.')
    return jwt.encode(payload, secret, algorithm='HS256')

def verify_token(token: str) -> dict | None:
    try:
        secret = os.getenv('JWT_SECRET')
        if not secret:
            return None
        return jwt.decode(token, secret, algorithms=['HS256'])
    except Exception:
        return None


# ── Email ────────────────────────────────────────────────────────────
def send_otp_email(to: str, otp: str, name: str = ''):
    try:
        server   = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
        port     = int(os.getenv('MAIL_PORT', 587))
        username = os.getenv('MAIL_USERNAME', '')
        password = os.getenv('MAIL_PASSWORD', '')
        from_    = os.getenv('MAIL_FROM', username)

        if not username or not password:
            print(f"[DEV] OTP for {to}: {otp}")   # fallback for dev
            return True

        msg = MIMEMultipart('alternative')
        msg['Subject'] = 'VoteSecure — Your verification code'
        msg['From']    = from_
        msg['To']      = to

        html = f"""
        <div style="font-family:sans-serif;max-width:480px;margin:auto;padding:32px;background:#0d0f1a;color:#fff;border-radius:16px">
          <h2 style="color:#34d399;margin-bottom:8px">VoteSecure</h2>
          <p>Hi {name or 'there'},</p>
          <p>Your email verification code is:</p>
          <div style="font-size:36px;font-weight:700;letter-spacing:12px;color:#34d399;background:rgba(52,211,153,.1);padding:20px;border-radius:10px;text-align:center;margin:20px 0">{otp}</div>
          <p style="color:#6b7280;font-size:13px">This code expires in 10 minutes. If you didn't request this, ignore this email.</p>
        </div>"""

        msg.attach(MIMEText(html, 'html'))
        with smtplib.SMTP(server, port) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(username, password)
            smtp.sendmail(from_, to, msg.as_string())
        return True
    except Exception:
        logging.exception('OTP email delivery failed')
        print(f"[DEV] OTP for {to}: {otp}")
        return False


# ── Audit log helper ─────────────────────────────────────────────────
def log_action(db, AuditLog, user_id, action, meta=None, ip=None):
    entry = AuditLog(
        user_id=user_id,
        action=action,
        meta=json.dumps(meta or {}),
        ip=ip or '0.0.0.0'
    )
    db.session.add(entry)
    db.session.commit()


# ── Auth middleware helper ───────────────────────────────────────────
def get_token_from_request(request) -> str | None:
    auth = request.headers.get('Authorization', '')
    if auth.startswith('Bearer '):
        return auth[7:]
    return request.cookies.get('token')

def require_auth(request, User):
    """Returns (user, error_dict). One of them will be None."""
    token = get_token_from_request(request)
    if not token:
        return None, {'ok': False, 'error': 'No token provided.'}
    payload = verify_token(token)
    if not payload:
        return None, {'ok': False, 'error': 'Session expired. Please log in again.'}
    user = User.query.get(payload['userId'])
    if not user:
        return None, {'ok': False, 'error': 'User not found.'}
    return user, None

def require_admin(request, User):
    user, err = require_auth(request, User)
    if err:
        return None, err
    if user.role != 'admin':
        return None, {'ok': False, 'error': 'Admin access required.'}
    return user, None


# ── PDF Report Generator ─────────────────────────────────────────────
def generate_results_pdf(elections):
    """Generate a PDF results report. Returns bytes."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, HRFlowable
        from reportlab.lib.units import mm

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4,
                                leftMargin=20*mm, rightMargin=20*mm,
                                topMargin=20*mm, bottomMargin=20*mm)
        styles = getSampleStyleSheet()
        story  = []

        # Title
        title_style = ParagraphStyle('title', parent=styles['Title'],
                                     fontSize=22, textColor=colors.HexColor('#1a1a2e'),
                                     spaceAfter=6)
        story.append(Paragraph('VoteSecure — Election Results Report', title_style))
        story.append(Paragraph(f'Generated: {datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")}',
                                styles['Normal']))
        story.append(Spacer(1, 12*mm))

        for el in elections:
            story.append(Paragraph(el['title'], styles['Heading2']))
            story.append(Paragraph(el.get('description', ''), styles['Normal']))
            story.append(Spacer(1, 4*mm))

            total = el['total_votes']
            table_data = [['Candidate', 'Party', 'Votes', '%']]
            for c in el['candidates']:
                pct = f"{round(c['votes']/total*100, 1)}%" if total > 0 else '0%'
                table_data.append([c['name'], c.get('party',''), str(c['votes']), pct])

            t = Table(table_data, colWidths=[70*mm, 50*mm, 25*mm, 20*mm])
            t.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1a1a2e')),
                ('TEXTCOLOR',  (0,0), (-1,0), colors.white),
                ('FONTNAME',   (0,0), (-1,0), 'Helvetica-Bold'),
                ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f0f4ff')]),
                ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cccccc')),
                ('FONTSIZE', (0,0), (-1,-1), 10),
                ('ALIGN', (2,0), (-1,-1), 'CENTER'),
            ]))
            story.append(t)
            story.append(Paragraph(f'Total votes: {total}  |  Status: {el["status"]}',
                                    styles['Normal']))
            story.append(Spacer(1, 8*mm))
            story.append(HRFlowable(width='100%', color=colors.HexColor('#cccccc')))
            story.append(Spacer(1, 6*mm))

        doc.build(story)
        buf.seek(0)
        return buf.read()
    except Exception:
        logging.exception('PDF generation failed')
        return None
