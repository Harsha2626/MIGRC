import os
from flask import Flask, g, request
from flask_migrate import Migrate
from flask_login import LoginManager, current_user
from flask_wtf import CSRFProtect
from flask_mail import Mail
from app.models import db, User, OrganizationMembership
from app.utils import timesince

migrate = Migrate()
login_manager = LoginManager()
csrf = CSRFProtect()
mail = Mail()


def create_app():
    app = Flask(__name__,
                template_folder=os.path.join(os.path.dirname(os.path.dirname(__file__)), 'templates'),
                static_folder=os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static'))

    app.config.from_object('config.Config')
    # Behind nginx: trust one proxy hop so request.remote_addr (login rate limit) and scheme are the client's.
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    @app.after_request
    def security_headers(resp):
        h = resp.headers
        h.setdefault('X-Content-Type-Options', 'nosniff')
        h.setdefault('X-Frame-Options', 'DENY')
        h.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        h.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
        # shortcut: no script-src CSP (templates use inline scripts), tighten once they're externalised
        h.setdefault('Content-Security-Policy', "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")
        if request.is_secure:
            h.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
        return resp
    # re-read per app: Config evaluates env at import, so a later DATABASE_URL (tests) would otherwise be ignored
    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', app.config['SQLALCHEMY_DATABASE_URI'])
    app.jinja_env.filters['timesince'] = timesince

    debug_enabled = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    if not debug_enabled and app.config['SECRET_KEY'] == 'migrc-dev-secret-key-change-in-production':
        app.logger.warning(
            'SECURITY WARNING: running with debug disabled (prod-like) but SECRET_KEY is still '
            'the default dev value. Set the SECRET_KEY environment variable before deploying.'
        )

    # Ensure upload folder exists
    os.makedirs(app.config.get('UPLOAD_FOLDER', 'uploads'), exist_ok=True)

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    mail.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message_category = 'info'

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    @app.before_request
    def load_current_org():
        if current_user.is_authenticated:
            from app.services.org_context import get_current_org
            g.current_org, g.current_membership = get_current_org()
        else:
            g.current_org, g.current_membership = None, None

    @app.context_processor
    def inject_org_context():
        if not current_user.is_authenticated:
            return {}
        memberships = OrganizationMembership.query.filter_by(user_id=current_user.id).all()
        return {
            'current_org': g.current_org,
            'current_membership': g.current_membership,
            'user_organizations': [m.organization for m in memberships],
        }

    @app.context_processor
    def inject_notifications():
        if not current_user.is_authenticated:
            return {}
        from app.models import Notification
        org_id = g.current_org.id if g.current_org else -1
        unread = Notification.query.filter_by(user_id=current_user.id, organization_id=org_id, is_read=False)
        return {
            'unread_notification_count': unread.count(),
            'recent_notifications': unread.order_by(Notification.created_at.desc()).limit(8).all(),
        }

    # Register blueprints
    from app.routes.auth import auth_bp
    from app.routes.main import main_bp
    from app.routes.compliance import compliance_bp
    from app.routes.risks import risks_bp
    from app.routes.policies import policies_bp
    from app.routes.audits import audits_bp
    from app.routes.vendors import vendors_bp
    from app.routes.vendor_portal import vendor_portal_bp
    from app.routes.assets import assets_bp
    from app.routes.people import people_bp
    from app.routes.notifications import notifications_bp
    from app.routes.reports import reports_bp
    from app.routes.integrations import integrations_bp
    from app.routes.setup import setup_bp
    from app.routes.organizations import organizations_bp
    from app.routes.google_oauth import google_oauth_bp
    from app.routes.entra_oauth import entra_oauth_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(compliance_bp)
    app.register_blueprint(risks_bp)
    app.register_blueprint(policies_bp)
    app.register_blueprint(audits_bp)
    app.register_blueprint(vendors_bp)
    app.register_blueprint(vendor_portal_bp)
    app.register_blueprint(assets_bp)
    app.register_blueprint(people_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(integrations_bp)
    app.register_blueprint(setup_bp)
    app.register_blueprint(organizations_bp)
    app.register_blueprint(google_oauth_bp)
    app.register_blueprint(entra_oauth_bp)
    from app.routes.azure import azure_bp
    app.register_blueprint(azure_bp)
    from app.routes.scans import scans_bp
    app.register_blueprint(scans_bp)
    from app.routes.okta import okta_bp
    app.register_blueprint(okta_bp)
    from app.routes.slack import slack_bp
    app.register_blueprint(slack_bp)
    from app.routes.jira import jira_bp
    app.register_blueprint(jira_bp)
    from app.routes.incidents import incidents_bp
    app.register_blueprint(incidents_bp)

    from app.cli import register_cli
    register_cli(app)

    with app.app_context():
        try:
            db.create_all()
            from app.services.deduplication import cleanup_duplicate_frameworks
            cleanup_duplicate_frameworks()
        except Exception as e:
            app.logger.warning(f"Database initialization/deduplication warning: {e}")

    return app
