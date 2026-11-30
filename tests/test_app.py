import os
import pytest

os.environ.setdefault("SECRET_KEY", "test-only-secret-key-at-least-32-characters")
os.environ.setdefault("JWT_SECRET", "test-only-jwt-secret-at-least-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("MAIL_SERVER", "")
os.environ.setdefault("MAIL_USERNAME", "")
os.environ.setdefault("MAIL_PASSWORD", "")
os.environ.setdefault("RATELIMIT_STORAGE_URI", "memory://")

from app import create_app
from models import db, User, OTP, Election, Candidate


@pytest.fixture()
def app():
    app = create_app()
    app.config.update(TESTING=True)
    yield app


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def voter(app):
    with app.app_context():
        user = User(name="Test Voter", email="voter@example.com",
                    password_hash="$2b$12$test-placeholder", role="voter", verified=True)
        db.session.add(user)
        db.session.commit()
        user_id = user.id
    return user_id


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_authentication_registration_and_login(app, client):
    response = client.post("/api/auth/register", json={
        "name": "Test Voter",
        "email": "new-voter@example.com",
        "password": "StrongPass123",
    })
    assert response.status_code == 200
    body = response.get_json()
    assert body["ok"] is True
    user_id = body["userId"]

    with app.app_context():
        otp = OTP.query.get("new-voter@example.com")
        assert otp is not None
        otp_hash = otp.hash

    from utils import hash_otp
    from unittest.mock import patch

    otp_code = "123456"
    with app.app_context():
        record = OTP.query.get("new-voter@example.com")
        record.hash = hash_otp(otp_code)
        db.session.commit()

    response = client.post("/api/auth/verify-otp", json={"userId": user_id, "otp": otp_code})
    assert response.status_code == 200
    assert response.get_json()["ok"] is True

    response = client.post("/api/auth/login", json={
        "email": "new-voter@example.com",
        "password": "StrongPass123",
    })
    assert response.status_code == 200
    assert response.get_json()["token"]


def test_voting_requires_authentication(client, app):
    with app.app_context():
        election = Election(title="Authorization Test", status="open")
        db.session.add(election)
        db.session.flush()
        election_id = election.id
        candidate = Candidate(election_id=election_id, name="Candidate One")
        db.session.add(candidate)
        db.session.commit()
        candidate_id = candidate.id

    response = client.post(f"/api/elections/{election_id}/vote", json={"candidateId": candidate_id})
    assert response.status_code == 401
    assert response.get_json()["ok"] is False


def test_duplicate_vote_is_rejected(app, client):
    with app.app_context():
        user = User(name="Ballot Voter", email="ballot@example.com",
                    password_hash="$2b$12$test-placeholder", role="voter", verified=True)
        election = Election(title="Duplicate Test", status="open")
        db.session.add_all([user, election])
        db.session.flush()
        candidate = Candidate(election_id=election.id, name="Candidate One")
        db.session.add(candidate)
        db.session.commit()
        user_id, election_id, candidate_id = user.id, election.id, candidate.id

    from utils import create_token
    token = create_token(user_id, "voter", "ballot@example.com")
    headers = bearer(token)

    first = client.post(f"/api/elections/{election_id}/vote",
                        headers=headers, json={"candidateId": candidate_id})
    assert first.status_code == 200
    assert first.get_json()["ok"] is True

    second = client.post(f"/api/elections/{election_id}/vote",
                         headers=headers, json={"candidateId": candidate_id})
    assert second.status_code == 200
    assert second.get_json()["error"] == "You already voted in this election."


def test_voter_cannot_access_admin_users(app, client):
    with app.app_context():
        user = User(name="Regular Voter", email="regular@example.com",
                    password_hash="$2b$12$test-placeholder", role="voter", verified=True)
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    from utils import create_token
    token = create_token(user_id, "voter", "regular@example.com")
    response = client.get("/api/admin/users", headers=bearer(token))
    assert response.status_code == 401
    assert response.get_json()["ok"] is False
