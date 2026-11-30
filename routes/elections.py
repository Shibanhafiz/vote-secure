from flask import Blueprint, request, jsonify
from sqlalchemy.exc import IntegrityError
from models import db, Election, Candidate, Vote, AuditLog, User
from utils import require_auth, require_admin, generate_receipt, log_action, validate_json, check_rate_limit, env_int

elections_bp = Blueprint('elections', __name__)
def get_ip(): return request.headers.get('X-Forwarded-For', request.remote_addr)
UUID_RE = r'[0-9a-fA-F-]{36}'
VOTE_SCHEMA = {'candidateId': {'type': 'str', 'required': True, 'min': 36, 'max': 36, 'pattern': UUID_RE}}
RECEIPT_SCHEMA = {'receipt': {'type': 'str', 'required': True, 'min': 64, 'max': 64, 'pattern': r'[0-9a-fA-F]{64}'}}
CANDIDATE_SCHEMA = {
    'name': {'type': 'str', 'required': True, 'min': 2, 'max': 200, 'pattern': r"[A-Za-z][A-Za-z .'\-]{1,199}"},
    'party': {'type': 'str', 'required': False, 'max': 200, 'pattern': r"(|[A-Za-z0-9][A-Za-z0-9 .'\-&]{0,199})"},
    'emoji': {'type': 'str', 'required': False, 'max': 10},
    'bio': {'type': 'str', 'required': False, 'max': 2000},
}
CREATE_SCHEMA = {
    'title': {'type': 'str', 'required': True, 'min': 3, 'max': 255},
    'description': {'type': 'str', 'required': False, 'max': 5000},
    'status': {'type': 'str', 'required': False, 'enum': ['upcoming', 'open', 'closed']},
    'candidates': {'type': 'list', 'required': False, 'max': 50, 'items': CANDIDATE_SCHEMA},
}
UPDATE_SCHEMA = {
    'title': {'type': 'str', 'required': False, 'min': 3, 'max': 255},
    'description': {'type': 'str', 'required': False, 'max': 5000},
    'status': {'type': 'str', 'required': False, 'enum': ['upcoming', 'open', 'closed']},
}


def valid_uuid(value):
    import re
    return isinstance(value, str) and re.fullmatch(UUID_RE, value)


def enforce_public_limit(action):
    limit = env_int('PUBLIC_RATE_LIMIT', 60, 1, 10000)
    window = env_int('PUBLIC_RATE_WINDOW_SECONDS', 60, 1, 86400)
    ok, retry = check_rate_limit(f'public:{action}:ip', get_ip() or 'unknown', limit, window)
    if not ok:
        return {'ok': False, 'error': 'Too many requests. Please try again later.', 'retryAfter': retry}
    return None


def enforce_user_limit(action, user_id):
    limit = env_int('USER_ACTION_RATE_LIMIT', 120, 1, 10000)
    window = env_int('USER_ACTION_RATE_WINDOW_SECONDS', 60, 1, 86400)
    ok, retry = check_rate_limit(f'user:{action}', user_id, limit, window)
    if not ok:
        return {'ok': False, 'error': 'Too many requests. Please try again later.', 'retryAfter': retry}
    return None

@elections_bp.route('/', methods=['GET'])
def get_elections():
    limited = enforce_public_limit('elections')
    if limited: return jsonify(limited), 429
    elections = Election.query.order_by(Election.created_at.desc()).all()
    return jsonify({'ok': True, 'elections': [e.to_dict() for e in elections]})

@elections_bp.route('/<eid>', methods=['GET'])
def get_election(eid):
    limited = enforce_public_limit('election_detail')
    if limited: return jsonify(limited), 429
    if not valid_uuid(eid): return jsonify({'ok': False, 'error': 'Not found.'}), 404
    e = Election.query.get(eid)
    if not e: return jsonify({'ok': False, 'error': 'Not found.'})
    return jsonify({'ok': True, 'election': e.to_dict()})

@elections_bp.route('/ledger', methods=['GET'])
def get_all_ledger():
    limited = enforce_public_limit('ledger')
    if limited: return jsonify(limited), 429
    votes = Vote.query.order_by(Vote.created_at.desc()).all()
    return jsonify({'ok': True, 'entries': [
        {'receipt': v.receipt, 'election_id': v.election_id, 'created_at': v.created_at.isoformat()} for v in votes]})

@elections_bp.route('/verify-receipt', methods=['POST'])
def verify_receipt():
    limited = enforce_public_limit('verify_receipt')
    if limited: return jsonify(limited), 429
    data, err = validate_json(request.get_json(silent=True), RECEIPT_SCHEMA)
    if err: return jsonify({'ok': False, 'error': err}), 400
    v = Vote.query.filter_by(receipt=data['receipt']).first()
    if not v: return jsonify({'ok': True, 'verified': False})
    return jsonify({'ok': True, 'verified': True, 'election_id': v.election_id, 'created_at': v.created_at.isoformat()})

@elections_bp.route('/<eid>/vote', methods=['POST'])
def cast_vote(eid):
    if not valid_uuid(eid): return jsonify({'ok': False, 'error': 'Election not found.'}), 404
    user, err = require_auth(request, User)
    if err: return jsonify(err), 401
    limited = enforce_user_limit('vote', user.id)
    if limited: return jsonify(limited), 429
    data, err = validate_json(request.get_json(silent=True), VOTE_SCHEMA)
    if err: return jsonify({'ok': False, 'error': err}), 400
    election = Election.query.get(eid)
    if not election: return jsonify({'ok': False, 'error': 'Election not found.'})
    if election.status != 'open': return jsonify({'ok': False, 'error': 'Election is not open.'})
    candidate = Candidate.query.filter_by(id=data['candidateId'], election_id=eid).first()
    if not candidate: return jsonify({'ok': False, 'error': 'Invalid candidate.'})
    if Vote.query.filter_by(voter_id=user.id, election_id=eid).first():
        return jsonify({'ok': False, 'error': 'You already voted in this election.'})
    receipt = generate_receipt(user.id, candidate.id, eid)
    db.session.add(Vote(voter_id=user.id, election_id=eid, candidate_id=candidate.id, receipt=receipt))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'ok': False, 'error': 'You already voted in this election.'})
    log_action(db, AuditLog, user.id, 'CAST_VOTE', {'election_id': eid, 'receipt': receipt}, get_ip())
    return jsonify({'ok': True, 'receipt': receipt})

@elections_bp.route('/my-votes', methods=['GET'])
def my_votes():
    user, err = require_auth(request, User)
    if err: return jsonify(err), 401
    limited = enforce_user_limit('my_votes', user.id)
    if limited: return jsonify(limited), 429
    votes = Vote.query.filter_by(voter_id=user.id).all()
    return jsonify({'ok': True, 'votes': [v.to_dict() for v in votes]})

@elections_bp.route('/admin/create', methods=['POST'])
def admin_create():
    user, err = require_admin(request, User)
    if err: return jsonify(err), 401
    data, validation_error = validate_json(request.get_json(silent=True), CREATE_SCHEMA)
    if validation_error: return jsonify({'ok': False, 'error': validation_error}), 400
    el = Election(title=data['title'], description=data.get('description',''),
                  status=data.get('status','upcoming'), created_by=user.id)
    db.session.add(el); db.session.flush()
    for c in data.get('candidates', []):
        db.session.add(Candidate(election_id=el.id, name=c.get('name',''),
                                  party=c.get('party',''), emoji=c.get('emoji','👤'), bio=c.get('bio','')))
    db.session.commit()
    log_action(db, AuditLog, user.id, 'CREATE_ELECTION', {'title': data['title']}, get_ip())
    return jsonify({'ok': True, 'id': el.id})

@elections_bp.route('/admin/<eid>/update', methods=['POST'])
def admin_update(eid):
    if not valid_uuid(eid): return jsonify({'ok': False, 'error': 'Not found.'}), 404
    user, err = require_admin(request, User)
    if err: return jsonify(err), 401
    el = Election.query.get(eid)
    if not el: return jsonify({'ok': False, 'error': 'Not found.'})
    data, validation_error = validate_json(request.get_json(silent=True), UPDATE_SCHEMA)
    if validation_error: return jsonify({'ok': False, 'error': validation_error}), 400
    if not data: return jsonify({'ok': False, 'error': 'No fields to update.'}), 400
    for field in ['title', 'description', 'status']:
        if field in data: setattr(el, field, data[field])
    db.session.commit()
    log_action(db, AuditLog, user.id, 'UPDATE_ELECTION', {'id': eid}, get_ip())
    return jsonify({'ok': True})

@elections_bp.route('/admin/<eid>/add-candidate', methods=['POST'])
def admin_add_candidate(eid):
    if not valid_uuid(eid): return jsonify({'ok': False, 'error': 'Not found.'}), 404
    user, err = require_admin(request, User)
    if err: return jsonify(err), 401
    el = Election.query.get(eid)
    if not el: return jsonify({'ok': False, 'error': 'Not found.'})
    if el.status == 'open': return jsonify({'ok': False, 'error': 'Cannot add to open election.'})
    data, validation_error = validate_json(request.get_json(silent=True), CANDIDATE_SCHEMA)
    if validation_error: return jsonify({'ok': False, 'error': validation_error}), 400
    db.session.add(Candidate(election_id=eid, name=data.get('name',''),
                              party=data.get('party',''), emoji=data.get('emoji','👤'), bio=data.get('bio','')))
    db.session.commit()
    log_action(db, AuditLog, user.id, 'ADD_CANDIDATE', {'name': data.get('name')}, get_ip())
    return jsonify({'ok': True})

@elections_bp.route('/admin/<eid>/remove-candidate/<cid>', methods=['DELETE'])
def admin_remove_candidate(eid, cid):
    if not valid_uuid(eid) or not valid_uuid(cid): return jsonify({'ok': False, 'error': 'Not found.'}), 404
    user, err = require_admin(request, User)
    if err: return jsonify(err), 401
    c = Candidate.query.filter_by(id=cid, election_id=eid).first()
    if not c: return jsonify({'ok': False, 'error': 'Not found.'})
    if c.vote_count() > 0: return jsonify({'ok': False, 'error': 'Cannot remove candidate with votes.'})
    db.session.delete(c); db.session.commit()
    log_action(db, AuditLog, user.id, 'REMOVE_CANDIDATE', {'election_id': eid, 'candidate_id': cid}, get_ip())
    return jsonify({'ok': True})
