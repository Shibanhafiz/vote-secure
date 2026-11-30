from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import uuid

db = SQLAlchemy()

def gen_uuid():
    return str(uuid.uuid4())


class User(db.Model):
    __tablename__ = 'users'
    id            = db.Column(db.String(36), primary_key=True, default=gen_uuid)
    name          = db.Column(db.String(120), nullable=False)
    email         = db.Column(db.String(200), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role          = db.Column(db.String(20), default='voter')
    verified      = db.Column(db.Boolean, default=False)
    failed_attempts = db.Column(db.Integer, default=0)
    locked        = db.Column(db.Boolean, default=False)
    lock_until    = db.Column(db.DateTime, nullable=True)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)

    votes     = db.relationship('Vote', backref='voter', lazy=True, cascade='all, delete-orphan')
    audit_logs = db.relationship('AuditLog', backref='user', lazy=True, foreign_keys='AuditLog.user_id')

    def to_dict(self):
        return {
            'id': self.id, 'name': self.name, 'email': self.email,
            'role': self.role, 'verified': self.verified,
            'locked': self.locked, 'failed_attempts': self.failed_attempts,
                        'created_at': self.created_at.isoformat()
        }


class OTP(db.Model):
    __tablename__ = 'otps'
    email      = db.Column(db.String(200), primary_key=True)
    hash       = db.Column(db.String(64), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    attempts   = db.Column(db.Integer, default=0)


class Election(db.Model):
    __tablename__ = 'elections'
    id          = db.Column(db.String(36), primary_key=True, default=gen_uuid)
    title       = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    status      = db.Column(db.String(20), default='upcoming')  # upcoming / open / closed
    opens_at    = db.Column(db.DateTime, nullable=True)
    closes_at   = db.Column(db.DateTime, nullable=True)
    created_by  = db.Column(db.String(36), db.ForeignKey('users.id'))
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    candidates = db.relationship('Candidate', backref='election',
                                  cascade='all, delete-orphan', lazy=True)
    votes      = db.relationship('Vote', backref='election', lazy=True)

    def total_votes(self):
        return len(self.votes)

    def to_dict(self, include_counts=True):
        d = {
            'id': self.id, 'title': self.title, 'description': self.description,
            'status': self.status, 'created_at': self.created_at.isoformat(),
            'opens_at': self.opens_at.isoformat() if self.opens_at else None,
            'closes_at': self.closes_at.isoformat() if self.closes_at else None,
            'candidates': [c.to_dict(include_votes=include_counts) for c in self.candidates],
            'total_votes': self.total_votes(),
        }
        return d


class Candidate(db.Model):
    __tablename__ = 'candidates'
    id          = db.Column(db.String(36), primary_key=True, default=gen_uuid)
    election_id = db.Column(db.String(36), db.ForeignKey('elections.id', ondelete='CASCADE'), nullable=False)
    name        = db.Column(db.String(200), nullable=False)
    party       = db.Column(db.String(200))
    emoji       = db.Column(db.String(10), default='👤')
    bio         = db.Column(db.Text)
    votes       = db.relationship('Vote', backref='candidate', lazy=True)

    def vote_count(self):
        return len(self.votes)

    def to_dict(self, include_votes=True):
        d = {'id': self.id, 'name': self.name, 'party': self.party,
             'emoji': self.emoji, 'bio': self.bio, 'election_id': self.election_id}
        if include_votes:
            d['votes'] = self.vote_count()
        return d


class Vote(db.Model):
    __tablename__ = 'votes'
    __table_args__ = (db.UniqueConstraint('voter_id', 'election_id', name='one_vote_per_election'),)
    id           = db.Column(db.String(36), primary_key=True, default=gen_uuid)
    voter_id     = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False)
    election_id  = db.Column(db.String(36), db.ForeignKey('elections.id'), nullable=False)
    candidate_id = db.Column(db.String(36), db.ForeignKey('candidates.id'), nullable=False)
    receipt      = db.Column(db.String(128), unique=True, nullable=False)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self, public=True):
        d = {'receipt': self.receipt, 'election_id': self.election_id,
             'created_at': self.created_at.isoformat()}
        if not public:
            d['candidate_id'] = self.candidate_id
        return d


class AuditLog(db.Model):
    __tablename__ = 'audit_log'
    id         = db.Column(db.String(36), primary_key=True, default=gen_uuid)
    user_id    = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True)
    action     = db.Column(db.String(100), nullable=False)
    meta       = db.Column(db.Text, default='{}')   # JSON string
    ip         = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        import json
        return {
            'id': self.id, 'user_id': self.user_id, 'action': self.action,
            'meta': json.loads(self.meta or '{}'), 'ip': self.ip,
            'created_at': self.created_at.isoformat()
        }
