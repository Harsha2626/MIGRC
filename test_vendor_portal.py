import hashlib
import os
import re
import tempfile
from datetime import datetime, timedelta

import pytest


@pytest.fixture
def app():
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    os.environ['DATABASE_URL'] = 'sqlite:///' + db_path
    os.environ['FLASK_ENV'] = 'development'
    from app import create_app
    flask_app = create_app()
    flask_app.config['TESTING'] = True
    flask_app.config['WTF_CSRF_ENABLED'] = False
    yield flask_app
    from app.models import db
    with flask_app.app_context():
        db.session.remove()
        db.engine.dispose()
    os.environ.pop('DATABASE_URL', None)
    os.environ.pop('FLASK_ENV', None)
    os.remove(db_path)


def _org(slug, email='v@vendor.test'):
    from app.models import (db, Organization, User, OrganizationMembership, Vendor,
                            QuestionnaireTemplate, QuestionnaireQuestion)
    org = Organization(name=slug.upper(), slug=slug)
    user = User(email=f'{slug}@example.com', password_hash='x', name=slug)
    db.session.add_all([org, user])
    db.session.flush()
    db.session.add(OrganizationMembership(user_id=user.id, organization_id=org.id, role='Admin'))
    v = Vendor(organization_id=org.id, name=f'Vendor {slug}', contact_email=email)
    t = QuestionnaireTemplate(organization_id=org.id, name=f'Tpl {slug}')
    db.session.add_all([v, t])
    db.session.flush()
    q = QuestionnaireQuestion(template_id=t.id, question_text='Do you encrypt data?', order=1)
    db.session.add(q)
    db.session.commit()
    return dict(org=org.id, user=user.id, vendor=v.id, tpl=t.id, q=q.id)


def _login(client, uid, org):
    with client.session_transaction() as s:
        s['_user_id'] = str(uid)
        s['_fresh'] = True
        s['current_org_id'] = org


def _send(client, ids):
    r = client.post(f"/vendors/{ids['vendor']}/assessments/send", data={'template_id': ids['tpl']}, follow_redirects=True)
    m = re.search(r'/vendor-portal/([\w-]+)', r.get_data(as_text=True))
    return r, (m.group(1) if m else None)


def test_flow(app):
    from app.models import db, VendorAssessment, ActivityLog
    with app.app_context():
        ids = _org('a')
    c = app.test_client()
    _login(c, ids['user'], ids['org'])
    r, token = _send(c, ids)
    assert token, r.get_data(as_text=True)[:2000]  # mail disabled: link flashed

    with app.app_context():
        a = VendorAssessment.query.one()
        assert a.token_hash == hashlib.sha256(token.encode()).hexdigest()
        assert token not in a.token_hash and a.sent_to_email == 'v@vendor.test'
        assert timedelta(days=29) < a.token_expires_at - datetime.utcnow() <= timedelta(days=30)

    anon = app.test_client()
    page = anon.get(f'/vendor-portal/{token}').get_data(as_text=True)
    assert 'Do you encrypt data?' in page and 'Vendor a' not in page and 'A</' not in page

    # save progress
    r = anon.post(f'/vendor-portal/{token}', data={'action': 'save', f"question_{ids['q']}": 'Yes'})
    assert r.status_code == 200
    with app.app_context():
        assert VendorAssessment.query.one().status == 'In Progress'

    # submit without attestation fails
    r = anon.post(f'/vendor-portal/{token}', data={'action': 'submit', f"question_{ids['q']}": 'Yes', 'attested_by': 'Bob'})
    assert 'tick the attestation' in r.get_data(as_text=True)
    with app.app_context():
        assert VendorAssessment.query.one().status == 'In Progress'

    # valid submit
    r = anon.post(f'/vendor-portal/{token}', data={'action': 'submit', f"question_{ids['q']}": 'Yes, AES-256',
                  'attest': '1', 'attested_by': 'Bob', 'attested_title': 'CISO'})
    assert 'Thank you' in r.get_data(as_text=True)
    with app.app_context():
        a = VendorAssessment.query.one()
        assert (a.status, a.verdict, a.attested_by, a.attested_title) == ('Completed', None, 'Bob', 'CISO')
        assert a.attested_at and a.completed_date
        assert a.responses.one().answer_text == 'Yes, AES-256'
        assert ActivityLog.query.filter_by(organization_id=ids['org']).count() >= 1

    # read-only afterwards, generic page
    assert anon.get(f'/vendor-portal/{token}').status_code == 404
    assert anon.post(f'/vendor-portal/{token}', data={'action': 'save', f"question_{ids['q']}": 'changed'}).status_code == 404
    with app.app_context():
        assert VendorAssessment.query.one().responses.one().answer_text == 'Yes, AES-256'


def test_unknown_and_expired(app):
    from app.models import db, VendorAssessment
    with app.app_context():
        ids = _org('a')
    c = app.test_client()
    _login(c, ids['user'], ids['org'])
    _, token = _send(c, ids)
    anon = app.test_client()
    unknown = anon.get('/vendor-portal/nope')
    assert unknown.status_code == 404
    with app.app_context():
        a = VendorAssessment.query.one()
        a.token_expires_at = datetime.utcnow() - timedelta(seconds=1)
        db.session.commit()
    expired = anon.get(f'/vendor-portal/{token}')
    assert expired.status_code == 404 and expired.data == unknown.data


def test_resend_rotates_token(app):
    from app.models import VendorAssessment
    with app.app_context():
        ids = _org('a')
    c = app.test_client()
    _login(c, ids['user'], ids['org'])
    _, old = _send(c, ids)
    with app.app_context():
        aid = VendorAssessment.query.one().id
    r = c.post(f"/vendors/{ids['vendor']}/assessments/{aid}/resend", follow_redirects=True)
    new = re.search(r'/vendor-portal/([\w-]+)', r.get_data(as_text=True)).group(1)
    assert new != old
    anon = app.test_client()
    assert anon.get(f'/vendor-portal/{old}').status_code == 404
    assert anon.get(f'/vendor-portal/{new}').status_code == 200


def test_cross_tenant_and_no_email(app):
    from app.models import VendorAssessment
    with app.app_context():
        a = _org('a')
        b = _org('b', email=None)
    cb = app.test_client()
    _login(cb, b['user'], b['org'])
    # org B cannot send for org A's vendor
    assert cb.post(f"/vendors/{a['vendor']}/assessments/send", data={'template_id': a['tpl']}).status_code == 404
    # vendor without contact_email: error, nothing created
    r = cb.post(f"/vendors/{b['vendor']}/assessments/send", data={'template_id': b['tpl']}, follow_redirects=True)
    assert 'no contact email' in r.get_data(as_text=True)
    with app.app_context():
        assert VendorAssessment.query.count() == 0
    # org A assessment: org B cannot resend it
    ca = app.test_client()
    _login(ca, a['user'], a['org'])
    _send(ca, a)
    with app.app_context():
        aid = VendorAssessment.query.one().id
    assert cb.post(f"/vendors/{a['vendor']}/assessments/{aid}/resend").status_code == 404


def test_csrf_form_carries_token(app):
    app.config['WTF_CSRF_ENABLED'] = True
    with app.app_context():
        ids = _org('a')
    c = app.test_client()
    _login(c, ids['user'], ids['org'])
    from app.models import VendorAssessment
    # CSRF on: send needs token, so create assessment directly
    with app.app_context():
        import secrets
        from app.models import db
        from app.routes.vendor_portal import hash_token
        tok = secrets.token_urlsafe(32)
        db.session.add(VendorAssessment(vendor_id=ids['vendor'], template_id=ids['tpl'], token_hash=hash_token(tok),
                                        token_expires_at=datetime.utcnow() + timedelta(days=1)))
        db.session.commit()
    anon = app.test_client()
    html = anon.get(f'/vendor-portal/{tok}').get_data(as_text=True)
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
    assert anon.post(f'/vendor-portal/{tok}', data={'action': 'save'}).status_code == 400
    assert anon.post(f'/vendor-portal/{tok}', data={'action': 'save', 'csrf_token': csrf}).status_code == 200


def test_portal_hardening(app, monkeypatch):
    sent = []
    monkeypatch.setattr('app.services.mail.send_vendor_email', lambda *a, **k: sent.append(a))
    with app.app_context():
        ids = _org('h')
    app.config['MAIL_ENABLED'] = True  # BASE_URL unset: must NOT email a Host-derived link
    c = app.test_client()
    _login(c, ids['user'], ids['org'])
    _, token = _send(c, ids)
    assert token and not sent

    anon = app.test_client()
    r = anon.get(f'/vendor-portal/{token}')
    assert r.headers['Cache-Control'] == 'no-store' and r.headers['Referrer-Policy'] == 'no-referrer'
    # submitting with no answers is refused and does not lock the assessment
    r = anon.post(f'/vendor-portal/{token}', data={'action': 'submit', 'attest': '1', 'attested_by': 'B', 'attested_title': 'CISO'})
    assert 'at least one question' in r.get_data(as_text=True)
    assert anon.get(f'/vendor-portal/{token}').status_code == 200

    app.config['BASE_URL'] = 'https://grc.example.com'
    _send(c, ids)
    assert sent and 'https://grc.example.com/vendor-portal/' in sent[0][2]
