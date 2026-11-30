from flask import Blueprint, request, jsonify
from datetime import datetime, timedelta
from models import db, User, OTP, AuditLog
from utils import (hash_password, check_password, generate_otp, hash_otp,
                   create_token, send_otp_email, log_action, require_auth,
                   validate_json, check_rate_limit, env_int, get_account_backoff,
                   record_account_failure, reset_account_backoff)

auth_bp = Blueprint('auth', __name__)

def get_ip():
    return request.headers.get('X-Forwarded-For', request.remote_addr)


# Applies configurable per-IP limits to authentication endpoints.
def enforce_auth_ip_limit(action):
    limit = env_int(f'AUTH_{action.upper()}_IP_LIMIT', env_int('AUTH_IP_LIMIT', 10, 1, 10000), 1, 10000)
    window = env_int('AUTH_IP_WINDOW_SECONDS', 60, 1, 86400)
    ok, retry = check_rate_limit(f'auth:{action}:ip', get_ip() or 'unknown', limit, window)
    if not ok:
        return {'ok': False, 'error': 'Too many requests. Please try again later.', 'retryAfter': retry}
    return None


REGISTER_SCHEMA = {
    'name': {'type': 'str', 'required': True, 'min': 2, 'max': 120, 'pattern': r"[A-Za-z][A-Za-z .'\-]{1,119}"},
    'email': {'type': 'str', 'required': True, 'min': 6, 'max': 200, 'lower': True, 'pattern': r'[^@\s]+@[^@\s]+\.[^@\s]+'},
    'password': {'type': 'str', 'required': True, 'trim': False, 'min': 8, 'max': 72, 'pattern': r'(?=.*[A-Z])(?=.*[0-9]).{8,72}'},
}
OTP_SCHEMA = {
    'userId': {'type': 'str', 'required': True, 'min': 36, 'max': 36, 'pattern': r'[0-9a-fA-F-]{36}'},
    'otp': {'type': 'str', 'required': True, 'min': 6, 'max': 6, 'pattern': r'[0-9]{6}'},
}
RESEND_SCHEMA = {
    'email': {'type': 'str', 'required': True, 'min': 6, 'max': 200, 'lower': True, 'pattern': r'[^@\s]+@[^@\s]+\.[^@\s]+'},
}
LOGIN_SCHEMA = {
    'email': {'type': 'str', 'required': True, 'min': 6, 'max': 200, 'lower': True, 'pattern': r'[^@\s]+@[^@\s]+\.[^@\s]+'},
    'password': {'type': 'str', 'required': True, 'trim': False, 'min': 1, 'max': 72},
}


# Registers a voter and sends a hashed OTP challenge.
@auth_bp.route('/register', methods=['POST'])
def register():
    limited = enforce_auth_ip_limit('register')
    if limited:
        return jsonify(limited), 429
    data, err = validate_json(request.get_json(silent=True), REGISTER_SCHEMA)
    if err:
        return jsonify({'ok': False, 'error': err}), 400
    name, email, password = data['name'], data['email'], data['password']
    if User.query.filter_by(email=email).first():
        return jsonify({'ok': False, 'error': 'Email already registered.'})

    user = User(name=name, email=email, password_hash=hash_password(password))
    db.session.add(user)
    db.session.commit()

    otp = generate_otp()
    existing = OTP.query.get(email)
    if existing:
        db.session.delete(existing)
        db.session.commit()
    db.session.add(OTP(email=email, hash=hash_otp(otp),
                       expires_at=datetime.utcnow() + timedelta(minutes=10)))
    db.session.commit()

    send_otp_email(email, otp, name)
    log_action(db, AuditLog, user.id, 'REGISTER', {'email': email}, get_ip())
    return jsonify({'ok': True, 'userId': user.id})


@auth_bp.route('/verify-otp', methods=['POST'])
def verify_otp():
    limited = enforce_auth_ip_limit('verify_otp')
    if limited:
        return jsonify(limited), 429
    data, err = validate_json(request.get_json(silent=True), OTP_SCHEMA)
    if err:
        return jsonify({'ok': False, 'error': err}), 400
    user = User.query.get(data['userId'])
    if not user:
        return jsonify({'ok': False, 'error': 'User not found.'})
    record = OTP.query.get(user.email)
    if not record:
        return jsonify({'ok': False, 'error': 'No OTP found.'})
    if datetime.utcnow() > record.expires_at:
        return jsonify({'ok': False, 'error': 'OTP expired.'})
    if record.attempts >= 5:
        return jsonify({'ok': False, 'error': 'Too many attempts.'})
    record.attempts += 1
    db.session.commit()
    if hash_otp(data['otp']) != record.hash:
        return jsonify({'ok': False, 'error': 'Invalid verification code.'})
    user.verified = True
    db.session.delete(record)
    db.session.commit()
    log_action(db, AuditLog, user.id, 'VERIFY_EMAIL', {}, get_ip())
    return jsonify({'ok': True})


@auth_bp.route('/resend-otp', methods=['POST'])
def resend_otp():
    limited = enforce_auth_ip_limit('resend_otp')
    if limited:
        return jsonify(limited), 429
    data, err = validate_json(request.get_json(silent=True), RESEND_SCHEMA)
    if err:
        return jsonify({'ok': False, 'error': err}), 400
    email = data['email']
    user  = User.query.filter_by(email=email).first()
    if not user or user.verified:
        return jsonify({'ok': False, 'error': 'Cannot resend OTP.'})
    otp = generate_otp()
    existing = OTP.query.get(email)
    if existing:
        db.session.delete(existing)
        db.session.commit()
    db.session.add(OTP(email=email, hash=hash_otp(otp),
                       expires_at=datetime.utcnow() + timedelta(minutes=10)))
    db.session.commit()
    send_otp_email(email, otp, user.name)
    return jsonify({'ok': True})


@auth_bp.route('/login', methods=['POST'])
def login():
    limited = enforce_auth_ip_limit('login')
    if limited:
        return jsonify(limited), 429
    data, err = validate_json(request.get_json(silent=True), LOGIN_SCHEMA)
    if err:
        return jsonify({'ok': False, 'error': err}), 400
    email, password = data['email'], data['password']

    account_limit = env_int('AUTH_LOGIN_ACCOUNT_LIMIT', 5, 1, 10000)
    account_window = env_int('AUTH_LOGIN_ACCOUNT_WINDOW_SECONDS', 300, 1, 86400)
    ok, retry = check_rate_limit('auth:login:account', email, account_limit, account_window)
    if not ok:
        return jsonify({'ok': False, 'error': 'Too many requests. Please try again later.', 'retryAfter': retry}), 429

    backoff = get_account_backoff(email)
    if backoff:
        return jsonify({'ok': False, 'error': 'Too many failed sign-in attempts. Please try again later.', 'retryAfter': backoff}), 429

    user = User.query.filter_by(email=email).first()
    if not user:
        record_account_failure(email)
        return jsonify({'ok': False, 'error': 'Invalid email or password.'})

    if not check_password(password, user.password_hash):
        user.failed_attempts = (user.failed_attempts or 0) + 1
        user.locked = False
        user.lock_until = None
        db.session.commit()
        delay = record_account_failure(email)
        log_action(db, AuditLog, user.id, 'LOGIN_FAILED', {'backoff_seconds': delay}, get_ip())
        return jsonify({'ok': False, 'error': 'Invalid email or password.'})

    if not user.verified:
        return jsonify({'ok': False, 'error': 'Please verify your email.',
                        'needsVerify': True, 'userId': user.id})

    user.failed_attempts = 0
    user.locked = False
    user.lock_until = None
    db.session.commit()
    reset_account_backoff(email)
    try:
        token = create_token(user.id, user.role, user.email)
    except RuntimeError as exc:
        return jsonify({'ok': False, 'error': 'Authentication is not configured.'}), 500
    log_action(db, AuditLog, user.id, 'LOGIN', {'email': email}, get_ip())
    return jsonify({'ok': True, 'token': token,
                    'user': {'id': user.id, 'name': user.name,
                             'email': user.email, 'role': user.role}})


# Returns the authenticated user's profile.
@auth_bp.route('/me', methods=['GET'])
def me():
    user, err = require_auth(request, User)
    if err:
        return jsonify(err), 401
    return jsonify({'ok': True, 'user': user.to_dict()})


# Records logout in the audit log.
@auth_bp.route('/logout', methods=['POST'])
def logout():
    user, err = require_auth(request, User)
    if user:
        log_action(db, AuditLog, user.id, 'LOGOUT', {}, get_ip())
    return jsonify({'ok': True})
