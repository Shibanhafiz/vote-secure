import os
import logging
from flask import Flask, send_from_directory, jsonify
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from dotenv import load_dotenv
from models import db, User
from utils import hash_password

load_dotenv()

def create_app():
    _validate_required_secrets()
    app = Flask(__name__, static_folder='static')
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///votesecure.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024

    db.init_app(app)
    CORS(app, origins=os.getenv('FRONTEND_URL', '*'), supports_credentials=True)
    limiter = Limiter(
        get_remote_address,
        app=app,
        default_limits=[os.getenv('PUBLIC_DEFAULT_LIMIT', '120 per minute')],
        storage_uri=os.getenv('RATELIMIT_STORAGE_URI', 'memory://'),
    )

    from routes.auth import auth_bp
    from routes.elections import elections_bp
    from routes.admin import admin_bp

    app.register_blueprint(auth_bp,      url_prefix='/api/auth')
    app.register_blueprint(elections_bp, url_prefix='/api/elections')
    app.register_blueprint(admin_bp,     url_prefix='/api/admin')

    limiter.limit(os.getenv('AUTH_DEFAULT_LIMIT', '10 per minute'))(auth_bp)
    limiter.limit(os.getenv('USER_DEFAULT_LIMIT', '240 per minute'))(elections_bp)
    limiter.limit(os.getenv('ADMIN_DEFAULT_LIMIT', '300 per minute'))(admin_bp)

    @app.route('/', defaults={'path': ''})
    @app.route('/<path:path>')
    def serve_frontend(path):
        static_file = os.path.join(app.static_folder or 'static', path)
        if path and os.path.exists(static_file):
            return send_from_directory(app.static_folder, path)
        index = os.path.join(app.static_folder or 'static', 'index.html')
        if os.path.exists(index):
            return send_from_directory(app.static_folder, 'index.html')
        return jsonify({'message': 'VoteSecure API running. Place VoteSecure.html in /static/index.html'})

    @app.route('/api/health')
    def health():
        return jsonify({'ok': True, 'status': 'VoteSecure API running'})

    @app.errorhandler(404)
    def not_found(e): return jsonify({'ok': False, 'error': 'Not found.'}), 404

    @app.errorhandler(429)
    def rate_limited(e): return jsonify({'ok': False, 'error': 'Too many requests.'}), 429

    @app.errorhandler(500)
    def server_error(e):
        app.logger.exception('Unhandled server error', exc_info=e)
        return jsonify({'ok': False, 'error': 'Server error.'}), 500

    with app.app_context():
        db.create_all()
        _seed_admin()
        _seed_elections()

    return app


def _validate_required_secrets():
    missing = [name for name in ['SECRET_KEY', 'JWT_SECRET'] if not os.getenv(name)]
    if missing:
        raise RuntimeError(f'Missing required environment variable(s): {", ".join(missing)}')
    for name in ['SECRET_KEY', 'JWT_SECRET']:
        if len(os.getenv(name, '')) < 32:
            raise RuntimeError(f'{name} must be at least 32 characters.')


def _seed_admin():
    email = os.getenv('ADMIN_EMAIL')
    password = os.getenv('ADMIN_PASSWORD')
    if not email or not password:
        print('[SEED] ADMIN_EMAIL and ADMIN_PASSWORD are required to seed admin.')
        return
    if not User.query.filter_by(email=email).first():
        from models import User as U
        u = U(name=os.getenv('ADMIN_NAME','Admin'), email=email,
              password_hash=hash_password(password),
              role='admin', verified=True)
        db.session.add(u); db.session.commit()
        print(f'[SEED] Admin created: {email}')


def _seed_elections():
    from models import Election, Candidate
    if Election.query.count() > 0: return
    admin = User.query.filter_by(role='admin').first()
    if not admin: return
    for el_data in [
        {'title':'General Presidential Election 2024','description':'Choose your next President','status':'open',
         'candidates':[
            {'name':'Alexandra Rivera','party':'Progressive Alliance','emoji':'🌿','bio':'Former Governor, 20 years public service'},
            {'name':'Marcus Chen','party':'Liberty Forward','emoji':'🦅','bio':'Tech entrepreneur, advocate for innovation'},
            {'name':'Priya Nair','party':'United Coalition','emoji':'⚖️','bio':'Constitutional lawyer, justice reformer'},
            {'name':"James O'Brien",'party':'New Horizons','emoji':'🌅','bio':'Climate scientist, environmental champion'},
         ]},
        {'title':'Senate District 7 Election','description':'Elect your Senate representative','status':'upcoming',
         'candidates':[
            {'name':'Diana Reyes','party':'Progressive Alliance','emoji':'🌊','bio':'Education reform advocate'},
            {'name':'Thomas Park','party':'Conservative Union','emoji':'🏛️','bio':'Business leader, 10 years city council'},
         ]},
    ]:
        el = Election(title=el_data['title'], description=el_data['description'],
                      status=el_data['status'], created_by=admin.id)
        db.session.add(el); db.session.flush()
        for c in el_data['candidates']:
            db.session.add(Candidate(election_id=el.id, **c))
    db.session.commit()
    print('[SEED] Sample elections created.')


if __name__ == '__main__':
    logging.basicConfig(level=os.getenv('LOG_LEVEL', 'INFO'))
    app = create_app()
    port = int(os.getenv('PORT', 5000))
    print(f'\nVoteSecure running at http://localhost:{port}')
    print(f'Admin: {os.getenv("ADMIN_EMAIL", "(not configured)")}')
    debug = os.getenv('FLASK_DEBUG', '0') == '1'
    app.run(host='0.0.0.0', port=port, debug=debug)
