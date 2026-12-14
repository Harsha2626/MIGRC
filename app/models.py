import json
from datetime import datetime, date
from flask import g
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(30), nullable=False, default='Viewer')
    is_active_user = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)

    # Role -> permission set.
    #   write            create/edit across compliance modules (risks, policies, vendors, assets,
    #                    people, evidence upload)
    #   delete           delete across all modules
    #   manage_users     create/invite users (Settings)
    #   audit_write      create/edit within the Audits module (Auditor's "manage audits")
    #   review_evidence  approve/reject evidence (Auditor's "review evidence")
    ROLE_PERMISSIONS = {
        'Admin':              {'write', 'delete', 'manage_users', 'audit_write', 'review_evidence'},
        'Compliance Manager': {'write', 'delete', 'audit_write', 'review_evidence'},
        'Auditor':            {'audit_write', 'review_evidence'},
        'Viewer':             set(),
    }

    def has_permission(self, perm):
        from flask import g
        membership = getattr(g, 'current_membership', None)
        role = membership.role if membership else self.role
        return perm in self.ROLE_PERMISSIONS.get(role, set())

    @property
    def can_write(self):
        return self.has_permission('write')

    @property
    def can_delete(self):
        return self.has_permission('delete')

    @property
    def can_manage_users(self):
        return self.has_permission('manage_users')

    @property
    def can_audit_write(self):
        return self.has_permission('audit_write')

    @property
    def can_review_evidence(self):
        return self.has_permission('review_evidence')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):
        return self.is_active_user


class Organization(db.Model):
    __tablename__ = 'organizations'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(100), unique=True, nullable=False)
    logo_path = db.Column(db.String(500))
    legal_name = db.Column(db.String(100))
    company_url = db.Column(db.String(200))
    work_arrangement = db.Column(db.String(20))
    business_address = db.Column(db.Text)
    industry = db.Column(db.String(100))
    geographic_scope = db.Column(db.JSON, default=list)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def has_logo(self):
        """True only if a logo is recorded AND its file exists - a DB row can outlive the file."""
        from flask import current_app
        import os
        return bool(self.logo_path) and os.path.isfile(os.path.join(current_app.config['UPLOAD_FOLDER'], self.logo_path))


class DepartmentOwner(db.Model):
    __tablename__ = 'department_owners'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False)
    department = db.Column(db.String(50), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('organization_id', 'department', name='uq_org_department'),)

    organization = db.relationship('Organization', backref='department_owners')
    owner = db.relationship('User')


class GoogleWorkspaceConnection(db.Model):
    """One org's connected Google Workspace account. Tokens are for the Admin SDK
    Directory API scope granted at connect time - see app/routes/google_oauth.py."""
    __tablename__ = 'google_workspace_connections'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, unique=True)
    google_email = db.Column(db.String(120), nullable=False)
    domain = db.Column(db.String(120))
    access_token = db.Column(db.Text, nullable=False)
    refresh_token = db.Column(db.Text)
    token_expiry = db.Column(db.DateTime)
    connected_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    connected_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_synced_at = db.Column(db.DateTime)

    organization = db.relationship('Organization', backref=db.backref('google_workspace_connection', uselist=False))
    connected_by = db.relationship('User')


class AzureConnection(db.Model):
    """One org's Azure subscription, accessed via a read-only service principal; see app/routes/azure.py.
    client_secret is Fernet-encrypted."""
    __tablename__ = 'azure_connections'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, unique=True)
    tenant_id = db.Column(db.String(64), nullable=False)
    client_id = db.Column(db.String(64), nullable=False)
    client_secret = db.Column(db.Text, nullable=False)
    subscription_id = db.Column(db.String(64), nullable=False)
    subscription_name = db.Column(db.String(255))
    connected_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    connected_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_synced_at = db.Column(db.DateTime)

    organization = db.relationship('Organization', backref=db.backref('azure_connection', uselist=False))
    connected_by = db.relationship('User')


class OktaConnection(db.Model):
    """One org's Okta tenant, accessed via a read-only API token; see app/routes/okta.py.
    api_token is Fernet-encrypted."""
    __tablename__ = 'okta_connections'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, unique=True)
    domain = db.Column(db.String(255), nullable=False)
    api_token = db.Column(db.Text, nullable=False)
    connected_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    connected_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_synced_at = db.Column(db.DateTime)

    organization = db.relationship('Organization', backref=db.backref('okta_connection', uselist=False))
    connected_by = db.relationship('User')


class SlackConnection(db.Model):
    """One org's Slack workspace, accessed via a bot token; see app/routes/slack.py.
    bot_token is Fernet-encrypted."""
    __tablename__ = 'slack_connections'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, unique=True)
    team_id = db.Column(db.String(32))
    team_name = db.Column(db.String(255))
    bot_token = db.Column(db.Text, nullable=False)
    channel = db.Column(db.String(100), nullable=False)
    connected_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    connected_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_synced_at = db.Column(db.DateTime)

    organization = db.relationship('Organization', backref=db.backref('slack_connection', uselist=False))
    connected_by = db.relationship('User')


class JiraConnection(db.Model):
    """One org's Jira Cloud site + project, accessed with an API token; see app/routes/jira.py.
    api_token is Fernet-encrypted."""
    __tablename__ = 'jira_connections'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, unique=True)
    site_url = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    api_token = db.Column(db.Text, nullable=False)
    project_key = db.Column(db.String(20), nullable=False)
    connected_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    connected_at = db.Column(db.DateTime, default=datetime.utcnow)

    organization = db.relationship('Organization', backref=db.backref('jira_connection', uselist=False))
    connected_by = db.relationship('User')


class IntegrationConnection(db.Model):
    """Generic provider connection (registry in app/integrations). config is a Fernet-encrypted JSON blob
    of the provider's credential fields."""
    __tablename__ = 'integration_connections'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False)
    provider = db.Column(db.String(40), nullable=False)
    config = db.Column(db.Text, nullable=False)
    account_label = db.Column(db.String(255))
    connected_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    connected_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_synced_at = db.Column(db.DateTime)
    __table_args__ = (db.UniqueConstraint('organization_id', 'provider'),)


class EntraConnection(db.Model):
    """One org's connected Microsoft Entra tenant (Graph directory sync). Tokens are Fernet-encrypted;
    see app/routes/entra_oauth.py. tenant_id is unique so a tenant can't be linked to two orgs."""
    __tablename__ = 'entra_connections'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, unique=True)
    tenant_id = db.Column(db.String(64), nullable=False, unique=True)
    account = db.Column(db.String(255), nullable=False)
    domain = db.Column(db.String(255))
    access_token = db.Column(db.Text, nullable=False)
    refresh_token = db.Column(db.Text)
    token_expiry = db.Column(db.DateTime)
    connected_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    connected_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_synced_at = db.Column(db.DateTime)

    organization = db.relationship('Organization', backref=db.backref('entra_connection', uselist=False))
    connected_by = db.relationship('User')


class OrganizationMembership(db.Model):
    __tablename__ = 'organization_memberships'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False)
    role = db.Column(db.String(30), nullable=False, default='Viewer')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('user_id', 'organization_id', name='uq_user_org'),)

    user = db.relationship('User', backref='memberships')
    organization = db.relationship('Organization', backref='memberships')


class Framework(db.Model):
    """A compliance framework's DEFINITION (name, controls, descriptions) lives in one of two
    places: organization_id IS NULL means it's part of the shared reference library (same for
    every org, like an industry standard, e.g. the seeded ISO 27001/SOC 2); organization_id set
    means an org added their own framework, visible only to them. Either way, each org's actual
    pass/fail progress against a framework's controls is tracked separately via ControlStatus."""
    __tablename__ = 'frameworks'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(50))
    icon = db.Column(db.String(50), default='globe')
    status = db.Column(db.String(30), default='In Progress')
    owner = db.Column(db.String(100))
    target_date = db.Column(db.Date)
    controls_detail = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    controls = db.relationship('Control', backref='framework', lazy='dynamic', cascade='all, delete-orphan')

    @staticmethod
    def visible_to(org_id):
        """Frameworks that appear in an org's active Compliance tracking: whatever private/custom
        framework the org created for itself, plus shared-library frameworks (organization_id IS
        NULL) the org has explicitly added via OrganizationFramework. The shared library itself is
        much bigger than this - see Framework.library() for the full catalog an org picks from."""
        if not org_id:
            return Framework.query.filter(db.false())
        added_ids = db.session.query(OrganizationFramework.framework_id).filter_by(organization_id=org_id)
        return Framework.query.filter(
            db.or_(
                Framework.organization_id == org_id,
                db.and_(Framework.organization_id.is_(None), Framework.id.in_(added_ids)),
            )
        )

    @staticmethod
    def library(org_id=None):
        """The full shared-library catalog (organization_id IS NULL) that 'Add Compliance
        Framework' lets an org pick from. Pass org_id to exclude frameworks that org already added."""
        query = Framework.query.filter(Framework.organization_id.is_(None))
        if org_id:
            added_ids = db.session.query(OrganizationFramework.framework_id).filter_by(organization_id=org_id)
            query = query.filter(~Framework.id.in_(added_ids))
        return query

    @property
    def is_shared(self):
        return self.organization_id is None

    @staticmethod
    def _current_org_id():
        org = getattr(g, 'current_org', None)
        return org.id if org else None

    def _status_count(self, status):
        org_id = self._current_org_id()
        if not org_id:
            return 0
        return (ControlStatus.query
            .join(Control, ControlStatus.control_id == Control.id)
            .filter(Control.framework_id == self.id, ControlStatus.organization_id == org_id, ControlStatus.status == status)
            .count())

    @property
    def total_controls(self):
        return self.controls.count()

    @property
    def passing(self):
        return self._status_count('Passing')

    @property
    def failing(self):
        return self._status_count('Failing')

    @property
    def not_applicable(self):
        return self._status_count('Not Applicable')

    @property
    def not_assessed(self):
        """Controls with no explicit org status yet default to Not Assessed, same as
        controls explicitly marked that way."""
        org_id = self._current_org_id()
        if not org_id:
            return self.total_controls
        assessed = self.passing + self.failing + self.not_applicable
        return self.total_controls - assessed

    @property
    def compliance_score(self):
        """Passing / (Total - N/A) × 100, for the current organization."""
        applicable = self.total_controls - self.not_applicable
        if applicable == 0:
            return 0.0
        return round((self.passing / applicable) * 100, 1)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'category': self.category,
            'icon': self.icon,
            'total_controls': self.total_controls,
            'controls_detail': self.controls_detail,
            'passing': self.passing,
            'failing': self.failing,
            'not_applicable': self.not_applicable,
            'not_assessed': self.not_assessed,
            'compliance_score': self.compliance_score,
            'status': self.status,
        }


class OrganizationFramework(db.Model):
    """Records that an organization has explicitly added a shared-library framework (opt-in) to
    its active Compliance tracking via 'Add Compliance Framework'. The shared library itself
    (organization_id IS NULL on Framework) is just a catalog - a framework only shows up in an
    org's Compliance section once a row exists here (see Framework.visible_to)."""
    __tablename__ = 'organization_frameworks'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False)
    framework_id = db.Column(db.Integer, db.ForeignKey('frameworks.id'), nullable=False)
    added_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('organization_id', 'framework_id', name='uq_org_added_fw'),)

    organization = db.relationship('Organization', backref=db.backref('added_frameworks', lazy='dynamic', cascade='all, delete-orphan'))
    framework = db.relationship('Framework', backref=db.backref('org_adoptions', lazy='dynamic', cascade='all, delete-orphan'))


class Control(db.Model):
    """A control's DEFINITION (code, title, description, test criteria) is shared across every
    organization, same as its parent Framework. Each org's actual assessment status and
    ownership is tracked separately via ControlStatus (see org_status/org_owner below)."""
    __tablename__ = 'controls'
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(100))
    framework_id = db.Column(db.Integer, db.ForeignKey('frameworks.id'), nullable=False)
    status = db.Column(db.String(30), default='Not Assessed')  # legacy/unused now — see ControlStatus
    owner = db.Column(db.String(100))  # legacy/unused now — see ControlStatus
    test_criteria = db.Column(db.Text)
    evidence_requirement = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    evidence_mappings = db.relationship('EvidenceMapping', backref='control', lazy='dynamic', cascade='all, delete-orphan')
    control_statuses = db.relationship('ControlStatus', backref='control', lazy='dynamic', cascade='all, delete-orphan')

    def _org_status_row(self, org_id=None):
        org_id = org_id or (g.current_org.id if getattr(g, 'current_org', None) else None)
        if not org_id:
            return None
        return ControlStatus.query.filter_by(control_id=self.id, organization_id=org_id).first()

    @property
    def org_status(self):
        row = self._org_status_row()
        return row.status if row else 'Not Assessed'

    @property
    def org_owner(self):
        row = self._org_status_row()
        return row.owner if row else None

    @property
    def org_scope_reason(self):
        row = self._org_status_row()
        return row.scope_reason if row else None


class ControlStatus(db.Model):
    """Per-organization tracking of a shared Control's assessment: pass/fail status and owner.
    One row per (organization, control); absence of a row means 'Not Assessed'."""
    __tablename__ = 'control_statuses'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False)
    control_id = db.Column(db.Integer, db.ForeignKey('controls.id'), nullable=False)
    status = db.Column(db.String(30), default='Not Assessed')
    owner = db.Column(db.String(100))
    scope_reason = db.Column(db.Text)  # why the control is out of scope (status 'Not Applicable')
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('organization_id', 'control_id', name='uq_org_control_status'),)


class Evidence(db.Model):
    __tablename__ = 'evidence'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    file_path = db.Column(db.String(500))
    file_name = db.Column(db.String(200))
    file_type = db.Column(db.String(50))
    file_size = db.Column(db.Integer)
    source_type = db.Column(db.String(50))
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    vendor_id = db.Column(db.Integer, db.ForeignKey('vendors.id'), nullable=True)
    audit_period_start = db.Column(db.Date)
    audit_period_end = db.Column(db.Date)
    status = db.Column(db.String(30), default='Pending Review')
    review_notes = db.Column(db.Text)
    reviewed_by = db.Column(db.String(100))
    reviewed_at = db.Column(db.DateTime)
    ai_suggested_status = db.Column(db.String(30))
    ai_confidence = db.Column(db.Float)
    ai_rationale = db.Column(db.Text)
    ai_reviewed_at = db.Column(db.DateTime)
    ai_gaps = db.Column(db.Text)  # JSON [{gap, suggestion, state: open|done|ignored}]
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    uploaded_by = db.relationship('User', backref='evidence_uploads')

    @property
    def gaps(self):
        try:
            return json.loads(self.ai_gaps) if self.ai_gaps else []
        except ValueError:
            return []

    @property
    def open_gap_count(self):
        return sum(1 for g in self.gaps if g.get('state') == 'open')
    evidence_mappings = db.relationship('EvidenceMapping', backref='evidence', lazy='dynamic', cascade='all, delete-orphan')


class EvidenceMapping(db.Model):
    __tablename__ = 'evidence_mappings'
    id = db.Column(db.Integer, primary_key=True)
    evidence_id = db.Column(db.Integer, db.ForeignKey('evidence.id'), nullable=False)
    control_id = db.Column(db.Integer, db.ForeignKey('controls.id'), nullable=False)
    status = db.Column(db.String(30), default='Mapped')
    mapped_at = db.Column(db.DateTime, default=datetime.utcnow)
    validated_at = db.Column(db.DateTime)

    @staticmethod
    def for_org(org_id, control_id=None):
        """EvidenceMapping rows whose Evidence belongs to org_id. Controls in the shared
        framework library are common to all tenants, so every read of mappings MUST go through
        this (or an equivalent Evidence.organization_id filter) to avoid cross-tenant leakage."""
        q = EvidenceMapping.query.join(Evidence, Evidence.id == EvidenceMapping.evidence_id) \
            .filter(Evidence.organization_id == (org_id if org_id else -1))
        if control_id is not None:
            q = q.filter(EvidenceMapping.control_id == control_id)
        return q


risk_controls = db.Table(
    'risk_controls',
    db.Column('risk_id', db.Integer, db.ForeignKey('risks.id'), primary_key=True),
    db.Column('control_id', db.Integer, db.ForeignKey('controls.id'), primary_key=True),
)


class Risk(db.Model):
    __tablename__ = 'risks'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    organization = db.relationship('Organization', foreign_keys=[organization_id])
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(50))
    likelihood = db.Column(db.String(20))
    impact = db.Column(db.String(20))
    score = db.Column(db.Integer)
    owner = db.Column(db.String(100))
    status = db.Column(db.String(30), default='Open')
    treatment = db.Column(db.String(30))
    treatment_plan = db.Column(db.Text)
    jira_key = db.Column(db.String(30))
    linked_control_id = db.Column(db.Integer, db.ForeignKey('controls.id'), nullable=True)
    residual_likelihood = db.Column(db.String(20), nullable=True)
    residual_impact = db.Column(db.String(20), nullable=True)
    residual_score = db.Column(db.Integer, nullable=True)
    last_reviewed = db.Column(db.String(20))
    next_review = db.Column(db.String(20))
    review_cycle_days = db.Column(db.Integer, default=90)
    created = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    linked_control = db.relationship('Control', foreign_keys=[linked_control_id], backref='risks')
    mitigating_controls = db.relationship('Control', secondary=risk_controls, backref='mitigated_risks')
    treatments = db.relationship('RiskTreatment', backref='risk', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'category': self.category,
            'likelihood': self.likelihood,
            'impact': self.impact,
            'score': self.score,
            'owner': self.owner,
            'status': self.status,
            'treatment': self.treatment,
            'created': self.created,
            'residual_likelihood': self.residual_likelihood,
            'residual_impact': self.residual_impact,
            'residual_score': self.residual_score,
        }


class RiskTreatment(db.Model):
    __tablename__ = 'risk_treatments'
    id = db.Column(db.Integer, primary_key=True)
    risk_id = db.Column(db.Integer, db.ForeignKey('risks.id'), nullable=False)
    action = db.Column(db.Text, nullable=False)
    owner = db.Column(db.String(100))
    department = db.Column(db.String(100))
    deadline = db.Column(db.String(20))
    status = db.Column(db.String(20), default='Planned')  # Planned, In Progress, Pending Approval, Needs Revision, Completed
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime)

    milestones = db.relationship('TreatmentMilestone', backref='treatment', lazy='dynamic', cascade='all, delete-orphan')

    @property
    def milestone_progress(self):
        total = self.milestones.count()
        if not total:
            return 0
        return round((self.milestones.filter_by(completed=True).count() / total) * 100)


class TreatmentMilestone(db.Model):
    __tablename__ = 'treatment_milestones'
    id = db.Column(db.Integer, primary_key=True)
    treatment_id = db.Column(db.Integer, db.ForeignKey('risk_treatments.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    due_date = db.Column(db.String(20))
    completed = db.Column(db.Boolean, default=False)


policy_assignees = db.Table(
    'policy_assignees',
    db.Column('policy_id', db.Integer, db.ForeignKey('policies.id'), primary_key=True),
    db.Column('user_id', db.Integer, db.ForeignKey('users.id'), primary_key=True),
)

policy_approvers = db.Table(
    'policy_approvers',
    db.Column('policy_id', db.Integer, db.ForeignKey('policies.id'), primary_key=True),
    db.Column('user_id', db.Integer, db.ForeignKey('users.id'), primary_key=True),
)

policy_controls = db.Table(
    'policy_controls',
    db.Column('policy_id', db.Integer, db.ForeignKey('policies.id'), primary_key=True),
    db.Column('control_id', db.Integer, db.ForeignKey('controls.id'), primary_key=True),
)


class Policy(db.Model):
    __tablename__ = 'policies'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    name = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text)
    version = db.Column(db.String(20), default='1.0')
    owner = db.Column(db.String(100))
    status = db.Column(db.String(30), default='Not Uploaded')
    framework = db.Column(db.String(50))
    last_reviewed = db.Column(db.String(20))
    next_review = db.Column(db.String(20))
    review_cycle_days = db.Column(db.Integer, default=180)
    file_path = db.Column(db.String(500))
    file_name = db.Column(db.String(200))
    external_url = db.Column(db.String(500))
    requirement_text = db.Column(db.Text)
    entities = db.Column(db.String(200), default='Organization Wide')
    effort_estimate = db.Column(db.String(10), default='Medium')
    recurrence = db.Column(db.String(20), default='Annually')
    department = db.Column(db.String(50))
    assigned_reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    acks = db.relationship('PolicyAcknowledgement', backref='policy', lazy='dynamic', cascade='all, delete-orphan')
    versions = db.relationship('PolicyVersion', backref='policy', lazy='dynamic', cascade='all, delete-orphan', order_by='PolicyVersion.created_at.desc()')
    reviews = db.relationship('PolicyReview', backref='policy', lazy='dynamic', cascade='all, delete-orphan', order_by='PolicyReview.reviewed_at.desc()')
    comments = db.relationship('PolicyComment', backref='policy', lazy='dynamic', cascade='all, delete-orphan', order_by='PolicyComment.created_at.desc()')
    approvals = db.relationship('PolicyApproval', backref='policy', lazy='dynamic', cascade='all, delete-orphan')
    assigned_reviewer = db.relationship('User', foreign_keys=[assigned_reviewer_id])
    assignees = db.relationship('User', secondary=policy_assignees, backref='assigned_policies')
    approvers = db.relationship('User', secondary=policy_approvers, backref='approver_policies')
    controls = db.relationship('Control', secondary=policy_controls, backref='policies')

    STATUS_FLOW = ['Not Uploaded', 'Draft', 'Needs Review', 'Pending Approval', 'Approved', 'Published', 'Retired']

    @property
    def acknowledgements(self):
        return self.acks.count()

    @property
    def total_employees(self):
        if self.organization_id:
            return Employee.query.filter_by(organization_id=self.organization_id).count()
        return Employee.query.count()

    @property
    def next_status(self):
        try:
            idx = self.STATUS_FLOW.index(self.status)
        except ValueError:
            return None
        return self.STATUS_FLOW[idx + 1] if idx + 1 < len(self.STATUS_FLOW) else None

    @property
    def content_state(self):
        if self.file_path:
            return 'file'
        if self.external_url:
            return 'external'
        if self.status == 'Not Uploaded':
            return 'blank'
        return 'content'

    @property
    def approval_progress(self):
        rows = self.approvals.all()
        if not rows:
            return (0, 0)
        return (len([r for r in rows if r.status == 'Approved']), len(rows))

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'content': self.content,
            'version': self.version,
            'owner': self.owner,
            'status': self.status,
            'framework': self.framework,
            'review_cycle_days': self.review_cycle_days,
            'department': self.department,
            'effort_estimate': self.effort_estimate,
            'recurrence': self.recurrence,
            'entities': self.entities,
        }


class PolicyAcknowledgement(db.Model):
    __tablename__ = 'policy_acknowledgements'
    id = db.Column(db.Integer, primary_key=True)
    policy_id = db.Column(db.Integer, db.ForeignKey('policies.id'), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    acknowledged_at = db.Column(db.DateTime, default=datetime.utcnow)

    employee = db.relationship('Employee')


class PolicyVersion(db.Model):
    __tablename__ = 'policy_versions'
    id = db.Column(db.Integer, primary_key=True)
    policy_id = db.Column(db.Integer, db.ForeignKey('policies.id'), nullable=False)
    version = db.Column(db.String(20))
    content = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.String(100))


class PolicyReview(db.Model):
    __tablename__ = 'policy_reviews'
    id = db.Column(db.Integer, primary_key=True)
    policy_id = db.Column(db.Integer, db.ForeignKey('policies.id'), nullable=False)
    reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    status = db.Column(db.String(20), default='Pending')  # Pending, Approved, Rejected
    comments = db.Column(db.Text)
    reviewed_at = db.Column(db.DateTime, default=datetime.utcnow)

    reviewer = db.relationship('User')


class PolicyComment(db.Model):
    __tablename__ = 'policy_comments'
    id = db.Column(db.Integer, primary_key=True)
    policy_id = db.Column(db.Integer, db.ForeignKey('policies.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User')


class PolicyApproval(db.Model):
    __tablename__ = 'policy_approvals'
    id = db.Column(db.Integer, primary_key=True)
    policy_id = db.Column(db.Integer, db.ForeignKey('policies.id'), nullable=False)
    approver_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    status = db.Column(db.String(20), default='Pending')  # Pending, Approved, Rejected
    comments = db.Column(db.Text)
    decided_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    approver = db.relationship('User')


class PolicyEvaluation(db.Model):
    """One AI-assisted evidence-sufficiency check of a policy, run via the local
    OpenCode compliance-auditor agent (see app/services/ai_opencode_policy_evaluation.py).
    Advisory only - never changes the policy's own content or status by itself;
    a human always has to act on the result (re-run workflow approvals, or the
    remediation fields below) for anything to actually change.

    verdict / verdict_code: `verdict` is the friendly, human-facing label the AI
    service has always returned ("Sufficient" / "Partially Sufficient" / "Insufficient").
    `verdict_code` is the normalized cross-feature verdict enum ("PASS" / "FAIL" /
    "NEEDS_REVIEW") added so this lines up with the same enum used elsewhere in the
    app's AI-assist features (see ai_opencode_policy_evaluation.VERDICT_CODE for the
    mapping) and so the UI can reach for the shared .badge-pass/-fail/-review classes
    without re-deriving the mapping in every template. Old rows created before this
    field existed will have verdict_code = None; templates fall back to badge-neutral
    for those.

    remediation_* fields: a lightweight, Evaluation-scoped "assignable task" - set
    automatically (remediation_status='Open') when verdict_code == 'FAIL', and
    updated by a human via the policy detail page's remediation panel. This is
    deliberately NOT the Remediation model (see below) - that model is a 1:1,
    non-nullable FK onto AuditFinding and is wired through the Audit module's
    routes/templates, which another workstream owns concurrently; extending it to
    also point at a PolicyEvaluation would mean loosening its unique/non-nullable
    FK and touching Audit-side code outside this feature's scope for comparatively
    little benefit. A few flag/assignee columns here are lower-risk and sufficient."""
    __tablename__ = 'policy_evaluations'
    id = db.Column(db.Integer, primary_key=True)
    policy_id = db.Column(db.Integer, db.ForeignKey('policies.id'), nullable=False)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    verdict = db.Column(db.String(30))  # Sufficient, Partially Sufficient, Insufficient
    verdict_code = db.Column(db.String(20))  # PASS, FAIL, NEEDS_REVIEW - normalized, see docstring above
    summary = db.Column(db.Text)
    missing_items = db.Column(db.JSON, default=list)
    updated_policy_content = db.Column(db.Text)
    evaluated_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    remediation_status = db.Column(db.String(20))  # None, 'Open', 'Resolved'
    remediation_assignee_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    remediation_due_date = db.Column(db.String(20))
    remediation_notes = db.Column(db.Text)

    policy = db.relationship('Policy', backref=db.backref(
        'evaluations', lazy='dynamic', cascade='all, delete-orphan',
        order_by='PolicyEvaluation.created_at.desc()'))
    evaluated_by = db.relationship('User', foreign_keys=[evaluated_by_id])
    remediation_assignee = db.relationship('User', foreign_keys=[remediation_assignee_id])

    BADGE_CLASS = {'PASS': 'badge-pass', 'FAIL': 'badge-fail', 'NEEDS_REVIEW': 'badge-review'}

    @property
    def badge_class(self):
        return self.BADGE_CLASS.get(self.verdict_code, 'badge-neutral')


class AiAuditorLock(db.Model):
    """Mutex row serializing access to *one machine's* local OpenCode compliance-auditor
    server (see app/services/ai_dispatch.py, shared by every AI-assist feature that talks to
    it - policy evaluation, control evidence review). That server isn't built for concurrent
    multi-caller use, so only one run_compliance_agent() call on a given machine may hold that
    machine's row at a time.

    Scoped per machine, not global. `id` is a deterministic hash of the caller's hostname
    (see `_machine_lock_id()` in ai_dispatch.py) rather than a hardcoded `1`, and `machine_id`
    records the hostname itself for readability/debugging. This matters
    because MIGRC's DATABASE_URL can be (and in practice is, for this project) a single
    Postgres instance shared across several developers' machines, while the OpenCode server
    each call talks to is local to the machine that made the call. A single global id=1 row
    would incorrectly serialize across machines - blocking developer A's call while
    developer B's completely independent local OpenCode server sits idle. Keying the row by
    machine instead means each machine gets its own lock (and its own independent stale-lock
    reclamation after LOCK_STALE_SECONDS), without ever blocking another machine's idle
    server."""
    __tablename__ = 'ai_auditor_lock'
    id = db.Column(db.Integer, primary_key=True)
    machine_id = db.Column(db.String(255), nullable=True)
    locked_by = db.Column(db.String(100), nullable=False)
    locked_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class Audit(db.Model):
    __tablename__ = 'audits'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    name = db.Column(db.String(200), nullable=False)
    framework = db.Column(db.String(100))
    auditor = db.Column(db.String(100))
    status = db.Column(db.String(30), default='Scheduled')
    start_date = db.Column(db.String(20))
    end_date = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    evidence_items = db.relationship('AuditEvidence', backref='audit', lazy='dynamic', cascade='all, delete-orphan')
    finding_items = db.relationship('AuditFinding', backref='audit', lazy='dynamic', cascade='all, delete-orphan')

    STATUS_FLOW = ['Scheduled', 'In Progress', 'Under Review', 'Completed']

    @property
    def evidence_total(self):
        return self.evidence_items.count()

    @property
    def evidence_collected(self):
        return self.evidence_items.filter_by(status='Collected').count()

    @property
    def findings(self):
        return self.finding_items.count()

    @property
    def open_findings(self):
        return self.finding_items.filter(AuditFinding.status.in_(['Open', 'In Progress'])).count()

    @property
    def next_status(self):
        try:
            idx = self.STATUS_FLOW.index(self.status)
        except ValueError:
            return None
        return self.STATUS_FLOW[idx + 1] if idx + 1 < len(self.STATUS_FLOW) else None

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'framework': self.framework,
            'auditor': self.auditor,
            'status': self.status,
            'start_date': self.start_date,
            'end_date': self.end_date,
            'findings': self.findings,
            'evidence_collected': self.evidence_collected,
            'evidence_total': self.evidence_total,
        }


class AuditEvidence(db.Model):
    """One row per control in an audit's scope; doubles as the scope list and the evidence checklist."""
    __tablename__ = 'audit_evidence'
    id = db.Column(db.Integer, primary_key=True)
    audit_id = db.Column(db.Integer, db.ForeignKey('audits.id'), nullable=False)
    control_id = db.Column(db.Integer, db.ForeignKey('controls.id'), nullable=False)
    evidence_id = db.Column(db.Integer, db.ForeignKey('evidence.id'), nullable=True)
    status = db.Column(db.String(30), default='Missing')
    collected_at = db.Column(db.DateTime)

    control = db.relationship('Control')
    evidence = db.relationship('Evidence')


class AuditFinding(db.Model):
    __tablename__ = 'audit_findings'
    id = db.Column(db.Integer, primary_key=True)
    audit_id = db.Column(db.Integer, db.ForeignKey('audits.id'), nullable=False)
    control_id = db.Column(db.Integer, db.ForeignKey('controls.id'), nullable=True)
    type = db.Column(db.String(30), default='Observation')  # Observation, Non-Conformity, Recommendation
    severity = db.Column(db.String(20), default='Medium')   # Low, Medium, High, Critical
    description = db.Column(db.Text)
    status = db.Column(db.String(20), default='Open')       # Open, In Progress, Remediated, Risk Accepted
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    control = db.relationship('Control')
    remediation = db.relationship('Remediation', backref='finding', uselist=False, cascade='all, delete-orphan')


class Remediation(db.Model):
    __tablename__ = 'remediations'
    id = db.Column(db.Integer, primary_key=True)
    finding_id = db.Column(db.Integer, db.ForeignKey('audit_findings.id'), nullable=False, unique=True)
    owner = db.Column(db.String(100))
    deadline = db.Column(db.String(20))
    status = db.Column(db.String(20), default='Planned')  # Planned, In Progress, Completed
    notes = db.Column(db.Text)
    completed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


VENDOR_REASSESSMENT_DAYS = 180


class Vendor(db.Model):
    __tablename__ = 'vendors'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50))
    status = db.Column(db.String(30), default='Under Review')
    website = db.Column(db.String(300))
    contact_name = db.Column(db.String(100))
    contact_email = db.Column(db.String(120))
    last_assessment = db.Column(db.String(20))
    next_assessment = db.Column(db.String(20))
    criticality = db.Column(db.String(20), default='Medium')  # Low, Medium, High, Critical
    risk_score = db.Column(db.Integer)  # 0-100, higher = riskier; set by services/vendor_risk.py
    risk_tier = db.Column(db.String(20))  # Low, Medium, High, Critical
    compliance = db.Column(db.JSON, default=list)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    assessments = db.relationship('VendorAssessment', backref='vendor', lazy='dynamic', cascade='all, delete-orphan')
    documents = db.relationship('Evidence', backref='vendor', lazy='dynamic', foreign_keys='Evidence.vendor_id')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'category': self.category,
            'status': self.status,
            'website': self.website,
            'contact_name': self.contact_name,
            'contact_email': self.contact_email,
            'compliance': self.compliance or [],
            'criticality': self.criticality or 'Medium',
        }


class QuestionnaireTemplate(db.Model):
    __tablename__ = 'questionnaire_templates'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    questions = db.relationship('QuestionnaireQuestion', backref='template', lazy='dynamic', cascade='all, delete-orphan', order_by='QuestionnaireQuestion.order')


class QuestionnaireQuestion(db.Model):
    __tablename__ = 'questionnaire_questions'
    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(db.Integer, db.ForeignKey('questionnaire_templates.id'), nullable=False)
    question_text = db.Column(db.Text, nullable=False)
    order = db.Column(db.Integer, default=0)


class VendorAssessment(db.Model):
    __tablename__ = 'vendor_assessments'
    id = db.Column(db.Integer, primary_key=True)
    vendor_id = db.Column(db.Integer, db.ForeignKey('vendors.id'), nullable=False)
    template_id = db.Column(db.Integer, db.ForeignKey('questionnaire_templates.id'), nullable=False)
    status = db.Column(db.String(20), default='Sent')  # Sent, In Progress, Completed
    verdict = db.Column(db.String(20), nullable=True)  # Pass, Fail, Needs Follow-up
    reviewer_notes = db.Column(db.Text)
    sent_date = db.Column(db.String(20))
    completed_date = db.Column(db.String(20))
    # Vendor-facing access: stored as sha256 hex of the emailed token, never the raw token.
    token_hash = db.Column(db.String(64), unique=True, index=True)
    token_expires_at = db.Column(db.DateTime)
    sent_to_email = db.Column(db.String(120))
    attested_by = db.Column(db.String(100))
    attested_title = db.Column(db.String(100))
    attested_at = db.Column(db.DateTime)

    template = db.relationship('QuestionnaireTemplate')
    responses = db.relationship('VendorAssessmentResponse', backref='assessment', lazy='dynamic', cascade='all, delete-orphan')


class VendorAssessmentResponse(db.Model):
    __tablename__ = 'vendor_assessment_responses'
    id = db.Column(db.Integer, primary_key=True)
    assessment_id = db.Column(db.Integer, db.ForeignKey('vendor_assessments.id'), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey('questionnaire_questions.id'), nullable=False)
    answer_text = db.Column(db.Text)

    question = db.relationship('QuestionnaireQuestion')


class SetupTask(db.Model):
    """Manual-completion tracking for Setup Wizard steps that have no natural data signal
    (e.g. 'connect an integration'). Steps backed by real data (policies, employees, ...)
    are marked done automatically and never get a row here."""
    __tablename__ = 'setup_tasks'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    task_key = db.Column(db.String(50), nullable=False)
    completed = db.Column(db.Boolean, default=False)
    completed_at = db.Column(db.DateTime)

    __table_args__ = (db.UniqueConstraint('organization_id', 'task_key', name='uq_org_setup_task'),)


class Asset(db.Model):
    __tablename__ = 'assets'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    name = db.Column(db.String(200), nullable=False)
    type = db.Column(db.String(50))
    resource_id = db.Column(db.String(300))
    region = db.Column(db.String(50))
    risk_associated = db.Column(db.String(50))
    environment = db.Column(db.String(50))
    owner = db.Column(db.String(100))
    classification = db.Column(db.String(30))
    status = db.Column(db.String(30), default='Active')
    cloud_provider = db.Column(db.String(30))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'type': self.type,
            'resource_id': self.resource_id,
            'region': self.region,
            'risk_associated': self.risk_associated,
            'environment': self.environment,
            'owner': self.owner,
            'classification': self.classification,
            'status': self.status,
            'cloud_provider': self.cloud_provider,
        }


class Employee(db.Model):
    __tablename__ = 'employees'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    department = db.Column(db.String(50))
    source = db.Column(db.String(50), default='Manual')
    status = db.Column(db.String(30), default='Active')
    monitoring_agent_installed = db.Column(db.Boolean, default=False)
    device_security_compliant = db.Column(db.Boolean, default=False)
    policy_acknowledged = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    offboarded_at = db.Column(db.DateTime)

    __table_args__ = (db.UniqueConstraint('organization_id', 'email', name='uq_org_employee_email'),)

    enrollments = db.relationship('TrainingCampaignEnrollment', backref='employee', lazy='dynamic', cascade='all, delete-orphan')
    access_grants = db.relationship('EmployeeAccess', backref='employee', lazy='dynamic', cascade='all, delete-orphan')

    @property
    def has_pending_tasks(self):
        if not self.policy_acknowledged:
            return True
        return self.enrollments.filter_by(completed=False).count() > 0

    @property
    def campaign_names(self):
        return [e.campaign.name for e in self.enrollments]

    @property
    def campaign_ids(self):
        return [e.campaign_id for e in self.enrollments]

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'email': self.email,
            'department': self.department,
            'source': self.source,
            'status': self.status,
            'monitoring_agent_installed': self.monitoring_agent_installed,
            'device_security_compliant': self.device_security_compliant,
            'policy_acknowledged': self.policy_acknowledged,
            'campaign_names': self.campaign_names,
        }


campaign_materials = db.Table(
    'campaign_materials',
    db.Column('campaign_id', db.Integer, db.ForeignKey('training_campaigns.id'), primary_key=True),
    db.Column('material_id', db.Integer, db.ForeignKey('training_materials.id'), primary_key=True),
)


class TrainingMaterial(db.Model):
    __tablename__ = 'training_materials'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    title = db.Column(db.String(200), nullable=False)
    type = db.Column(db.String(20), default='Document')  # Document, Link, Video
    file_path = db.Column(db.String(500))
    file_name = db.Column(db.String(200))
    url = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    ICON_BY_TYPE = {'Document': 'fa-file-pdf', 'Link': 'fa-link', 'Video': 'fa-circle-play'}

    @property
    def icon(self):
        return self.ICON_BY_TYPE.get(self.type, 'fa-file')


class TrainingCampaign(db.Model):
    __tablename__ = 'training_campaigns'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.String(500))
    status = db.Column(db.String(30), default='Draft')
    launch_date = db.Column(db.String(20))
    end_date = db.Column(db.String(20))
    timezone = db.Column(db.String(50), default='(GMT+05:30) Asia/Calcutta')
    no_end_date = db.Column(db.Boolean, default=False)
    sla_days = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    enrollments = db.relationship('TrainingCampaignEnrollment', backref='campaign', lazy='dynamic', cascade='all, delete-orphan')
    materials = db.relationship('TrainingMaterial', secondary=campaign_materials, backref='campaigns')

    @property
    def total_enrolled(self):
        return self.enrollments.count()

    @property
    def completed_count(self):
        return self.enrollments.filter_by(completed=True).count()

    @property
    def completion_rate(self):
        total = self.total_enrolled
        return round((self.completed_count / total) * 100) if total else 0


class TrainingCampaignEnrollment(db.Model):
    __tablename__ = 'training_campaign_enrollments'
    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.Integer, db.ForeignKey('training_campaigns.id'), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    completed = db.Column(db.Boolean, default=False)
    completed_at = db.Column(db.DateTime)


class EmployeeAccess(db.Model):
    __tablename__ = 'employee_access'
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    vendor_id = db.Column(db.Integer, db.ForeignKey('vendors.id'), nullable=False)
    access_level = db.Column(db.String(30), default='Standard')
    granted_at = db.Column(db.DateTime, default=datetime.utcnow)

    vendor = db.relationship('Vendor', backref='employee_access')


access_review_applications = db.Table(
    'access_review_applications',
    db.Column('access_review_id', db.Integer, db.ForeignKey('access_reviews.id'), primary_key=True),
    db.Column('vendor_id', db.Integer, db.ForeignKey('vendors.id'), primary_key=True),
)


class AccessReview(db.Model):
    __tablename__ = 'access_reviews'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    name = db.Column(db.String(200), nullable=False)
    owner = db.Column(db.String(100))
    status = db.Column(db.String(30), default='Created')
    review_period_start = db.Column(db.String(20))
    review_period_end = db.Column(db.String(20))
    recurrence = db.Column(db.String(20), default='Once')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    applications = db.relationship('Vendor', secondary=access_review_applications, backref='access_reviews')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'owner': self.owner,
            'status': self.status,
            'review_period_start': self.review_period_start,
            'review_period_end': self.review_period_end,
            'recurrence': self.recurrence,
            'applications': [v.name for v in self.applications],
        }


class ComplianceSnapshot(db.Model):
    __tablename__ = 'compliance_snapshots'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    framework_id = db.Column(db.Integer, db.ForeignKey('frameworks.id'), nullable=False)
    score = db.Column(db.Float, default=0.0)
    passing = db.Column(db.Integer, default=0)
    failing = db.Column(db.Integer, default=0)
    not_assessed = db.Column(db.Integer, default=0)
    not_applicable = db.Column(db.Integer, default=0)
    total_controls = db.Column(db.Integer, default=0)
    snapshot_date = db.Column(db.Date, default=date.today)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('organization_id', 'framework_id', 'snapshot_date', name='uq_org_framework_snapshot_date'),)

    framework = db.relationship('Framework', backref='snapshots')


class DashboardSnapshot(db.Model):
    __tablename__ = 'dashboard_snapshots'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    snapshot_date = db.Column(db.Date, default=date.today)
    open_risks = db.Column(db.Integer, default=0)
    active_policies = db.Column(db.Integer, default=0)
    pending_evidence = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('organization_id', 'snapshot_date', name='uq_org_dashboard_snapshot_date'),)


incident_controls = db.Table(
    'incident_controls',
    db.Column('incident_id', db.Integer, db.ForeignKey('incidents.id'), primary_key=True),
    db.Column('control_id', db.Integer, db.ForeignKey('controls.id'), primary_key=True),
)

incident_risks = db.Table(
    'incident_risks',
    db.Column('incident_id', db.Integer, db.ForeignKey('incidents.id'), primary_key=True),
    db.Column('risk_id', db.Integer, db.ForeignKey('risks.id'), primary_key=True),
)


class Incident(db.Model):
    """Security incident, tracked Detected -> Triaged -> Contained -> Eradicated -> Recovered -> Closed.
    Post-incident review fields live on the incident itself. Always query with organization_id."""
    __tablename__ = 'incidents'
    SEVERITIES = ['Low', 'Medium', 'High', 'Critical']
    STATUSES = ['Detected', 'Triaged', 'Contained', 'Eradicated', 'Recovered', 'Closed']
    CATEGORIES = ['Malware', 'Phishing', 'Data Breach', 'Unauthorized Access', 'Denial of Service',
                  'Insider Threat', 'Lost/Stolen Device', 'Vendor/Third Party', 'Misconfiguration', 'Other']

    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    severity = db.Column(db.String(20), nullable=False, default='Medium')
    status = db.Column(db.String(20), nullable=False, default='Detected')
    category = db.Column(db.String(50))
    detected_at = db.Column(db.DateTime, default=datetime.utcnow)
    reported_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    affected_assets = db.Column(db.Text)
    root_cause = db.Column(db.Text)
    resolution_summary = db.Column(db.Text)
    closed_at = db.Column(db.DateTime)
    # Post-incident review
    lessons_learned = db.Column(db.Text)
    follow_up_actions = db.Column(db.Text)
    review_completed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    reported_by = db.relationship('User', foreign_keys=[reported_by_id])
    owner = db.relationship('User', foreign_keys=[owner_id])
    controls = db.relationship('Control', secondary=incident_controls, backref='incidents')
    risks = db.relationship('Risk', secondary=incident_risks, backref='incidents')
    timeline = db.relationship('IncidentTimelineEntry', backref='incident', cascade='all, delete-orphan',
                               order_by='IncidentTimelineEntry.created_at.desc(), IncidentTimelineEntry.id.desc()')

    @property
    def is_open(self):
        return self.status != 'Closed'

    @property
    def resolution_hours(self):
        if self.closed_at and self.detected_at:
            return (self.closed_at - self.detected_at).total_seconds() / 3600.0
        return None


class IncidentTimelineEntry(db.Model):
    __tablename__ = 'incident_timeline_entries'
    ENTRY_TYPES = ['note', 'status_change', 'action']
    id = db.Column(db.Integer, primary_key=True)
    incident_id = db.Column(db.Integer, db.ForeignKey('incidents.id'), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    entry_type = db.Column(db.String(20), nullable=False, default='note')
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    author = db.relationship('User')


class ActivityLog(db.Model):
    __tablename__ = 'activity_log'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    action = db.Column(db.String(30), nullable=False)
    entity_type = db.Column(db.String(30), nullable=False)
    entity_name = db.Column(db.String(200))
    description = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User')


class NDAAcceptance(db.Model):
    """A Trust Center visitor's NDA acceptance — unlocks gated document downloads for their session."""
    __tablename__ = 'nda_acceptances'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), nullable=False, index=True)
    name = db.Column(db.String(100))
    company = db.Column(db.String(150))
    ip_address = db.Column(db.String(45))
    accepted_at = db.Column(db.DateTime, default=datetime.utcnow)


class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    type = db.Column(db.String(30), nullable=False)
    # deadline_approaching, evidence_rejected, risk_escalated, policy_review_due, finding_assigned
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.String(400))
    link = db.Column(db.String(300))
    is_read = db.Column(db.Boolean, default=False)
    dedupe_key = db.Column(db.String(200), index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User')
