from flask import Blueprint, request, jsonify, make_response
from models import db, User, AuditLog, Election, Vote
from utils import require_admin, log_action, generate_results_pdf, validate_json
import csv, io, json

admin_bp = Blueprint('admin', __name__)
def get_ip(): return request.headers.get('X-Forwarded-For', request.remote_addr)
UUID_RE = r'[0-9a-fA-F-]{36}'
AUDIT_FILTER_SCHEMA = {
    'action': {'type': 'str', 'required': False, 'max': 100, 'pattern': r'[A-Z_]*'},
    'userId': {'type': 'str', 'required': False, 'min': 36, 'max': 36, 'pattern': UUID_RE},
}


def valid_uuid(value):
    import re
    return isinstance(value, str) and re.fullmatch(UUID_RE, value)

@admin_bp.route('/users', methods=['GET'])
def get_users():
    user, err = require_admin(request, User)
    if err: return jsonify(err), 401
    return jsonify({'ok': True, 'users': [u.to_dict() for u in User.query.all()]})

@admin_bp.route('/users/<uid>/unlock', methods=['POST'])
def unlock_user(uid):
    if not valid_uuid(uid): return jsonify({'ok': False, 'error': 'User not found.'}), 404
    admin, err = require_admin(request, User)
    if err: return jsonify(err), 401
    u = User.query.get(uid)
    if not u: return jsonify({'ok': False, 'error': 'User not found.'})
    u.locked = False; u.failed_attempts = 0; u.lock_until = None
    db.session.commit()
    log_action(db, AuditLog, admin.id, 'ADMIN_UNLOCK_USER', {'target': uid}, get_ip())
    return jsonify({'ok': True})

@admin_bp.route('/audit-log', methods=['GET'])
def get_audit_log():
    user, err = require_admin(request, User)
    if err: return jsonify(err), 401
    filters = {k: v for k, v in request.args.items() if k in AUDIT_FILTER_SCHEMA and v}
    data, validation_error = validate_json(filters, AUDIT_FILTER_SCHEMA)
    if validation_error: return jsonify({'ok': False, 'error': validation_error}), 400
    action_filter = data.get('action', '')
    user_filter   = data.get('userId', '')
    q = AuditLog.query.order_by(AuditLog.created_at.desc())
    if action_filter: q = q.filter(AuditLog.action.ilike(f'%{action_filter}%'))
    if user_filter:   q = q.filter(AuditLog.user_id == user_filter)
    logs = q.limit(500).all()
    return jsonify({'ok': True, 'logs': [l.to_dict() for l in logs]})

@admin_bp.route('/audit-log/export-csv', methods=['GET'])
def export_csv():
    user, err = require_admin(request, User)
    if err: return jsonify(err), 401
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(['ID', 'UserID', 'Action', 'Timestamp', 'IP', 'Meta'])
    for l in logs:
        writer.writerow([l.id, l.user_id, l.action, l.created_at.isoformat(), l.ip, l.meta])
    response = make_response(buf.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = 'attachment; filename=audit-log.csv'
    return response

@admin_bp.route('/results/export-pdf', methods=['GET'])
def export_pdf():
    user, err = require_admin(request, User)
    if err: return jsonify(err), 401
    elections = [e.to_dict() for e in Election.query.all()]
    pdf_bytes = generate_results_pdf(elections)
    if not pdf_bytes:
        return jsonify({'ok': False, 'error': 'PDF generation failed.'})
    response = make_response(pdf_bytes)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = 'attachment; filename=results.pdf'
    return response

@admin_bp.route('/stats', methods=['GET'])
def get_stats():
    user, err = require_admin(request, User)
    if err: return jsonify(err), 401
    return jsonify({'ok': True, 'stats': {
        'total_users':     User.query.count(),
        'verified_users':  User.query.filter_by(verified=True).count(),
        'locked_users':    User.query.filter_by(locked=True).count(),
        'total_elections': Election.query.count(),
        'open_elections':  Election.query.filter_by(status='open').count(),
        'total_votes':     Vote.query.count(),
        'audit_entries':   AuditLog.query.count(),
    }})
