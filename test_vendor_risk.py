import os
import tempfile
from datetime import date, timedelta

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
    with flask_app.app_context():
        yield flask_app
        from app.models import db
        db.session.remove()
        db.engine.dispose()
    os.environ.pop('DATABASE_URL', None)
    os.environ.pop('FLASK_ENV', None)
    os.remove(db_path)


FUTURE = (date.today() + timedelta(days=30)).isoformat()
PAST = (date.today() - timedelta(days=1)).isoformat()


def _org(slug):
    from app.models import db, Organization
    o = Organization(name=slug, slug=slug)
    db.session.add(o)
    db.session.commit()
    return o.id


def _vendor(org_id, crit='Medium', nxt=FUTURE, compliance=None, name='V'):
    from app.models import db, Vendor
    v = Vendor(organization_id=org_id, name=name, criticality=crit, next_assessment=nxt, compliance=compliance or [])
    db.session.add(v)
    db.session.commit()
    return v


def _assess(v, verdict, attested=True, questions=2, answers=2):
    from app.models import (db, QuestionnaireTemplate, QuestionnaireQuestion,
                            VendorAssessment, VendorAssessmentResponse)
    t = QuestionnaireTemplate(name='T')
    db.session.add(t)
    db.session.flush()
    qs = [QuestionnaireQuestion(template_id=t.id, question_text=f'q{i}', order=i) for i in range(questions)]
    db.session.add_all(qs)
    db.session.flush()
    a = VendorAssessment(vendor_id=v.id, template_id=t.id, status='Completed', verdict=verdict,
                         completed_date=date.today().isoformat(),
                         attested_at=__import__('datetime').datetime.utcnow() if attested else None)
    db.session.add(a)
    db.session.flush()
    for q in qs[:answers]:
        db.session.add(VendorAssessmentResponse(assessment_id=a.id, question_id=q.id, answer_text='yes'))
    db.session.commit()
    return a


def test_tier_boundaries():
    from app.services.vendor_risk import tier_for
    assert [tier_for(s) for s in (0, 24, 25, 49, 50, 74, 75, 100)] == \
        ['Low', 'Low', 'Medium', 'Medium', 'High', 'High', 'Critical', 'Critical']


def test_no_assessment_vendor_and_factors_explain_score(app):
    from app.services.vendor_risk import compute_vendor_risk
    v = _vendor(_org('a'), crit='High')
    r = compute_vendor_risk(v)
    assert r['score'] == 28 + 30 == sum(f['points'] for f in r['factors'])
    assert any(f['label'] == 'Never assessed' for f in r['factors'])
    assert r['tier'] == 'High'


def test_failed_vs_passed(app):
    from app.services.vendor_risk import compute_vendor_risk
    org = _org('a')
    bad, good = _vendor(org, name='bad'), _vendor(org, name='good')
    _assess(bad, 'Fail', attested=False, answers=0)
    _assess(good, 'Pass')
    rb, rg = compute_vendor_risk(bad), compute_vendor_risk(good)
    assert rg['score'] == 15
    assert rb['score'] == 15 + 25 + 5 + 10
    assert rb['tier'] == 'High' and rg['tier'] == 'Low'


def test_overdue_and_missing_next_date(app):
    from app.services.vendor_risk import compute_vendor_risk
    org = _org('a')
    base = compute_vendor_risk(_vendor(org, nxt=FUTURE))['score']
    assert compute_vendor_risk(_vendor(org, nxt=PAST))['score'] == base + 10
    assert compute_vendor_risk(_vendor(org, nxt=None))['score'] == base + 5


def test_criticality_ordering_and_certs(app):
    from app.services.vendor_risk import compute_vendor_risk
    org = _org('a')
    s = [compute_vendor_risk(_vendor(org, crit=c))['score'] for c in ('Low', 'Medium', 'High', 'Critical')]
    assert s == sorted(s) and len(set(s)) == 4
    plain = compute_vendor_risk(_vendor(org, crit='Critical'))['score']
    certd = compute_vendor_risk(_vendor(org, crit='Critical', compliance=['SOC 2', 'ISO 27001']))['score']
    assert certd == plain - 10
    assert compute_vendor_risk(_vendor(org, crit='Critical', compliance=list('abcde')))['score'] == plain - 15


def test_refresh_all_is_org_scoped(app):
    from app.models import db
    from app.services.vendor_risk import refresh_all
    a, b = _org('a'), _org('b')
    va, vb = _vendor(a, crit='Critical'), _vendor(b, crit='Critical')
    assert refresh_all(a) == 1
    db.session.refresh(va), db.session.refresh(vb)
    assert va.risk_score == 40 + 30 and va.risk_tier == 'High'
    assert vb.risk_score is None and vb.risk_tier is None
