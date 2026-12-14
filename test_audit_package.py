"""Tests for the auditor ZIP pack: app.services.audit_package.build_audit_package and
GET /audits/<id>/package.zip. Throwaway sqlite db, tmp_path upload folder, PDF renderer stubbed."""
import csv
import hashlib
import io
import os
import tempfile
import uuid
import zipfile

import pytest


@pytest.fixture
def app(tmp_path):
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    os.environ['DATABASE_URL'] = 'sqlite:///' + db_path
    os.environ['FLASK_ENV'] = 'development'
    from app import create_app
    flask_app = create_app()
    flask_app.config['TESTING'] = True
    flask_app.config['WTF_CSRF_ENABLED'] = False
    flask_app.config['UPLOAD_FOLDER'] = str(tmp_path)
    yield flask_app
    from app.models import db
    with flask_app.app_context():
        db.session.remove()
        db.engine.dispose()
    os.environ.pop('DATABASE_URL', None)
    os.environ.pop('FLASK_ENV', None)
    os.remove(db_path)


@pytest.fixture(autouse=True)
def fake_pdf(monkeypatch):
    # The PDF renderer is out of scope here; keep the pack builder fast and dep-free.
    monkeypatch.setattr('app.services.audit_package.build_audit_report_pdf',
                        lambda *a, **k: b'%PDF-fake', raising=False)


def _make_org(app, name):
    from app.models import db, Organization, User, OrganizationMembership
    u = uuid.uuid4().hex[:8]
    with app.app_context():
        org = Organization(name=f'{name}{u}', slug=f'{name}{u}'.lower())
        db.session.add(org)
        db.session.flush()
        user = User(email=f'{u}@t.local', name=name, role='Admin')
        user.set_password('password123')
        db.session.add(user)
        db.session.flush()
        db.session.add(OrganizationMembership(user_id=user.id, organization_id=org.id, role='Admin'))
        db.session.commit()
        return org.id, user.id


def _make_audit(app, org_id, folder, other_org_id=None):
    """Audit with 3 controls: C1 evidence file, C2 Missing, C3 evidence owned by other_org (if given).
    Returns (audit_id, {code: file_bytes})."""
    from app.models import (db, Framework, Control, Evidence, Audit, AuditEvidence,
                            AuditFinding, Remediation)
    with app.app_context():
        fw = Framework(name='ISO T', description='d', category='Security', icon='shield')
        db.session.add(fw)
        db.session.flush()
        ctrls = {}
        for code in ('C1', 'C2', 'C3'):
            c = Control(code=code, title=f'Control {code}', description='d', category='G',
                        framework_id=fw.id)
            db.session.add(c)
            db.session.flush()
            ctrls[code] = c.id
        audit = Audit(organization_id=org_id, name='Audit One', framework='ISO T', status='In Progress')
        db.session.add(audit)
        db.session.flush()

        contents = {}

        def add_ev(code, owner_org, fname, data):
            (folder / fname).write_bytes(data)
            ev = Evidence(organization_id=owner_org, title=code, file_path=fname, file_name=fname,
                          status='Approved')
            db.session.add(ev)
            db.session.flush()
            db.session.add(AuditEvidence(audit_id=audit.id, control_id=ctrls[code], evidence_id=ev.id,
                                         status='Collected'))
            contents[code] = data

        add_ev('C1', org_id, 'c1-policy.txt', b'policy evidence bytes')
        db.session.add(AuditEvidence(audit_id=audit.id, control_id=ctrls['C2'], status='Missing'))
        if other_org_id:
            add_ev('C3', other_org_id, 'c3-secret.txt', b'OTHER ORG SECRET')
        f = AuditFinding(audit_id=audit.id, control_id=ctrls['C2'], type='Non-Conformity',
                         severity='High', description='No evidence provided')
        db.session.add(f)
        db.session.flush()
        db.session.add(Remediation(finding_id=f.id, owner='Bob', deadline='2026-12-31'))
        db.session.commit()
        return audit.id, contents


def _build(app, audit_id, folder):
    from app.models import Audit, db
    from app.services.audit_package import build_audit_package
    with app.app_context():
        return build_audit_package(db.session.get(Audit, audit_id), str(folder))


def _zip(data):
    return zipfile.ZipFile(io.BytesIO(data))


def _manifest(z):
    lines = z.read('MANIFEST.sha256').decode().splitlines()
    return [tuple(l.split('  ', 1)) for l in lines if l]


@pytest.fixture
def pkg(app, tmp_path):
    org_id, _ = _make_org(app, 'Acme')
    audit_id, contents = _make_audit(app, org_id, tmp_path)
    data, mhash = _build(app, audit_id, tmp_path)
    return dict(data=data, mhash=mhash, audit_id=audit_id, contents=contents, org_id=org_id)


def test_zip_has_all_expected_entries(pkg):
    names = _zip(pkg['data']).namelist()
    for n in ('README.txt', 'audit_report.pdf', 'index.csv', 'findings.csv', 'MANIFEST.sha256'):
        assert n in names
    aid = pkg['audit_id']
    assert f'AUD{aid}-C1-01/c1-policy.txt' in names


def test_manifest_matches_every_entry_and_is_complete(pkg):
    z = _zip(pkg['data'])
    entries = _manifest(z)
    paths = [p for _, p in entries]
    assert paths == sorted(paths)
    assert set(paths) == {n for n in z.namelist() if n != 'MANIFEST.sha256' and not n.endswith('/')}
    for digest, path in entries:
        assert hashlib.sha256(z.read(path)).hexdigest() == digest, path


def test_returned_hash_is_sha256_of_manifest(pkg):
    assert pkg['mhash'] == hashlib.sha256(_zip(pkg['data']).read('MANIFEST.sha256')).hexdigest()


def test_missing_evidence_row_has_blank_file_and_hash(pkg):
    z = _zip(pkg['data'])
    text = z.read('index.csv').decode()
    assert text.splitlines()[0].lstrip('﻿') == (
        'Evidence ID,Control,Control title,Audit status,File,SHA-256,Human status,AI verdict,'
        'AI confidence,Open AI gaps,Collected at')
    rows = list(csv.DictReader(io.StringIO(text.lstrip('﻿'))))
    by_ctrl = {r['Control']: r for r in rows}
    assert by_ctrl['C2']['Audit status'] == 'Missing'
    assert by_ctrl['C2']['File'] == '' and by_ctrl['C2']['SHA-256'] == ''
    assert by_ctrl['C1']['SHA-256'] == hashlib.sha256(pkg['contents']['C1']).hexdigest()


def test_tampering_breaks_manifest(pkg):
    z = _zip(pkg['data'])
    digest, path = next(e for e in _manifest(z) if e[1].endswith('c1-policy.txt'))
    tampered = z.read(path) + b'x'
    assert hashlib.sha256(tampered).hexdigest() != digest


def test_other_orgs_evidence_is_excluded(app, tmp_path):
    org_a, _ = _make_org(app, 'Acme')
    org_b, _ = _make_org(app, 'Evil')
    audit_id, _ = _make_audit(app, org_a, tmp_path, other_org_id=org_b)
    data, _ = _build(app, audit_id, tmp_path)
    z = _zip(data)
    assert not any('c3-secret' in n for n in z.namelist())
    assert not any(b'OTHER ORG SECRET' in z.read(n) for n in z.namelist())
    assert hashlib.sha256(b'OTHER ORG SECRET').hexdigest() not in z.read('index.csv').decode()


def _login(client, user_id, org_id):
    with client.session_transaction() as s:
        s['_user_id'] = str(user_id)
        s['_fresh'] = True
        s['current_org_id'] = org_id


def test_route_download_scoping_and_auth(app, tmp_path):
    org_a, user_a = _make_org(app, 'Acme')
    org_b, user_b = _make_org(app, 'Other')
    audit_id, _ = _make_audit(app, org_a, tmp_path)
    url = f'/audits/{audit_id}/package.zip'

    anon = app.test_client().get(url)
    assert anon.status_code in (302, 401)

    other = app.test_client()
    _login(other, user_b, org_b)
    assert other.get(url).status_code == 404

    client = app.test_client()
    _login(client, user_a, org_a)
    resp = client.get(url)
    assert resp.status_code == 200
    assert resp.mimetype == 'application/zip'
    assert 'attachment' in resp.headers['Content-Disposition']
    z = _zip(resp.data)
    assert resp.headers['X-Package-SHA256'] == hashlib.sha256(z.read('MANIFEST.sha256')).hexdigest()
    from app.models import ActivityLog
    with app.app_context():
        assert ActivityLog.query.filter_by(action='exported', entity_type='Audit').count() == 1


def test_hardening_ownerless_evidence_odd_codes_duplicate_codes_and_csv_formulas(app, tmp_path):
    from app.models import (db, Framework, Control, Evidence, Audit, AuditEvidence, AuditFinding)
    org_id, _ = _make_org(app, 'Hard')
    with app.app_context():
        fw = Framework(name='ISO H', description='d', category='Security', icon='shield')
        db.session.add(fw)
        db.session.flush()
        audit = Audit(organization_id=org_id, name='Hard', framework='ISO H')
        db.session.add(audit)
        db.session.flush()

        def add(code, owner, fname, data, title='T'):
            (tmp_path / fname).write_bytes(data)
            c = Control(code=code, title=title, description='d', category='G', framework_id=fw.id)
            ev = Evidence(organization_id=owner, title=fname, file_path=fname, file_name=fname, status='Approved')
            db.session.add_all([c, ev])
            db.session.flush()
            db.session.add(AuditEvidence(audit_id=audit.id, control_id=c.id, evidence_id=ev.id, status='Collected'))

        add('A.5/1', org_id, 'slash.txt', b'slash')                 # code with '/'
        add('DUP', org_id, 'd1.txt', b'dup one', title='=SUM(1)')   # same code twice, formula title
        add('DUP', org_id, 'd2.txt', b'dup two')
        add('NOORG', None, 'orphan.txt', b'OWNERLESS SECRET')       # ownerless evidence must not leak
        db.session.add(AuditFinding(audit_id=audit.id, type='Observation', severity='Low',
                                    description='=HYPERLINK("http://x","y")'))
        db.session.commit()
        aid = audit.id
    data, _ = _build(app, aid, tmp_path)
    z = _zip(data)
    names = z.namelist()
    assert not any(n.startswith('/') or '..' in n for n in names)
    assert len([n for n in names if n.endswith(('d1.txt', 'd2.txt'))]) == 2          # no silent collision
    assert not any(b'OWNERLESS SECRET' in z.read(n) for n in names)
    ids = [r['Evidence ID'] for r in csv.DictReader(io.StringIO(z.read('index.csv').decode()))]
    assert len(ids) == len(set(ids)) == 4
    assert "'=SUM(1)" in z.read('index.csv').decode()
    assert "'=HYPERLINK" in z.read('findings.csv').decode()
    assert all(not l or '/' not in l.split('  ', 1)[1].split('/')[0] for l in z.read('MANIFEST.sha256').decode().splitlines())


def test_new_audit_and_sync_pick_up_existing_compliance_evidence(app, tmp_path):
    from app.models import (db, Framework, Control, Evidence, EvidenceMapping, Audit)
    org_id, user_id = _make_org(app, 'Sync')
    other_org, _ = _make_org(app, 'Foreign')
    with app.app_context():
        fw = Framework(name='ISO S', description='d', category='Security', icon='shield', organization_id=org_id)
        db.session.add(fw)
        db.session.flush()
        ids = {}
        for code, owner, status in (('S1', org_id, 'Approved'), ('S2', org_id, 'Rejected'),
                                    ('S3', other_org, 'Approved'), ('S4', org_id, 'Pending Review'), ('S5', org_id, None)):
            c = Control(code=code, title=code, description='d', category='G', framework_id=fw.id)
            db.session.add(c)
            db.session.flush()
            ids[code] = c.id
            if status:
                ev = Evidence(organization_id=owner, title=code, file_name=f'{code}.txt', status=status)
                db.session.add(ev)
                db.session.flush()
                db.session.add(EvidenceMapping(evidence_id=ev.id, control_id=c.id))
        db.session.commit()
        fw_id = fw.id
    c = app.test_client()
    _login(c, user_id, org_id)
    r = c.post('/audits/add', data={'name': 'A', 'framework_id': fw_id, 'csrf_token': 'x'})
    assert r.status_code == 302
    with app.app_context():
        a = Audit.query.filter_by(name='A').one()
        got = {ae.control.code: ae.status for ae in a.evidence_items}
        assert got == {'S1': 'Collected', 'S2': 'Missing', 'S3': 'Missing', 'S4': 'Collected', 'S5': 'Missing'}
        aid = a.id
        # evidence arrives after the audit exists -> manual sync links it, and re-sync is a no-op
        ev = Evidence(organization_id=org_id, title='late', file_name='late.txt', status='Approved')
        db.session.add(ev)
        db.session.flush()
        db.session.add(EvidenceMapping(evidence_id=ev.id, control_id=ids['S5']))
        db.session.commit()
    assert c.post(f'/audits/{aid}/sync-evidence', data={'csrf_token': 'x'}).status_code == 302
    with app.app_context():
        assert Audit.query.get(aid).evidence_collected == 3
    c.post(f'/audits/{aid}/sync-evidence', data={'csrf_token': 'x'})
    with app.app_context():
        assert Audit.query.get(aid).evidence_collected == 3


def test_suggested_findings_from_ai_gaps_accept_and_dedupe(app, tmp_path):
    import json
    from app.models import db, Framework, Control, Evidence, Audit, AuditEvidence, AuditFinding
    org_id, user_id = _make_org(app, 'Sug')
    with app.app_context():
        fw = Framework(name='ISO G', description='d', category='Security', icon='shield', organization_id=org_id)
        db.session.add(fw)
        db.session.flush()
        a = Audit(organization_id=org_id, name='G', framework='ISO G')
        db.session.add(a)
        db.session.flush()
        ctl = {}
        for code in ('G1', 'G2'):
            c = Control(code=code, title=f'T{code}', description='d', category='X', framework_id=fw.id)
            db.session.add(c)
            db.session.flush()
            ctl[code] = c.id
        ev = Evidence(organization_id=org_id, title='pol', file_name='p.txt', status='Pending Review',
                      ai_suggested_status='Rejected',
                      ai_gaps=json.dumps([{'gap': 'No review cadence', 'suggestion': 'Add quarterly reviews', 'state': 'open'},
                                          {'gap': 'Already fixed', 'suggestion': '', 'state': 'done'}]))
        db.session.add(ev)
        db.session.flush()
        db.session.add(AuditEvidence(audit_id=a.id, control_id=ctl['G1'], evidence_id=ev.id, status='Collected'))
        db.session.add(AuditEvidence(audit_id=a.id, control_id=ctl['G2'], status='Missing'))
        db.session.commit()
        aid = a.id
    from app.routes.audits import suggest_findings
    with app.app_context():
        props = suggest_findings(db.session.get(Audit, aid))
        assert len(props) == 2                                   # done gap excluded
        gap = next(p for p in props if p['control'] == 'G1')
        miss = next(p for p in props if p['control'] == 'G2')
        assert (gap['type'], gap['severity']) == ('Non-Conformity', 'High') and 'Add quarterly reviews' in gap['description']
        assert miss['description'].startswith('G2: no evidence collected')
    c = app.test_client()
    _login(c, user_id, org_id)
    assert b'Suggested findings from AI review' in c.get(f'/audits/{aid}').data
    c.post(f'/audits/{aid}/findings/accept-suggested', data={'keys': [gap['key'], 'forged-key']})
    with app.app_context():
        fs = AuditFinding.query.filter_by(audit_id=aid).all()
        assert len(fs) == 1 and fs[0].description == gap['description'] and fs[0].status == 'Open'
        assert [p['control'] for p in suggest_findings(db.session.get(Audit, aid))] == ['G2']   # accepted one not re-suggested


def _member(app, org_id, role):
    from app.models import db, User, OrganizationMembership
    u = uuid.uuid4().hex[:8]
    with app.app_context():
        user = User(email=f'{u}@t.local', name=role, role=role)
        user.set_password('password123')
        db.session.add(user)
        db.session.flush()
        db.session.add(OrganizationMembership(user_id=user.id, organization_id=org_id, role=role))
        db.session.commit()
        return user.id


def test_findings_ui_reflects_saved_state_and_roles(app, tmp_path):
    from app.models import db, Audit, AuditFinding
    org_id, admin_id = _make_org(app, 'Roles')
    audit_id, _ = _make_audit(app, org_id, tmp_path)
    auditor, viewer = _member(app, org_id, 'Auditor'), _member(app, org_id, 'Viewer')
    with app.app_context():
        f = AuditFinding(audit_id=audit_id, type='Observation', severity='Low', description='Old text', status='Open')
        db.session.add(f)
        db.session.commit()
        fid = f.id
    page = lambda cl: cl.get(f'/audits/{audit_id}').data.decode()
    ca, cv, cd = app.test_client(), app.test_client(), app.test_client()
    _login(ca, auditor, org_id); _login(cv, viewer, org_id); _login(cd, admin_id, org_id)

    # Viewer: read-only - no edit controls, and the server refuses writes too
    v = page(cv)
    assert 'Old text' in v and 'Add remediation' not in v and 'Edit finding' not in v and 'Log finding' not in v
    cv.post(f'/audits/{audit_id}/findings/{fid}/remediation', data={'status': 'Completed', 'owner': 'x'})
    cv.post(f'/audits/{audit_id}/findings/{fid}/edit', data={'type': 'Observation', 'severity': 'Low', 'description': 'hack'})
    with app.app_context():
        f = db.session.get(AuditFinding, fid)
        assert f.remediation is None and f.description == 'Old text'

    # Auditor: sees edit controls; saving remediation changes what the page shows
    a = page(ca)
    assert 'Add remediation' in a and 'Edit finding' in a and 'No remediation plan yet' in a
    assert 'Delete</button>' not in a                       # Auditor has no 'delete' permission
    r = ca.post(f'/audits/{audit_id}/findings/{fid}/remediation',
                data={'owner': 'Bob', 'deadline': '2000-01-01', 'status': 'In Progress', 'notes': 'patching'})
    assert r.status_code == 302 and r.headers['Location'].endswith(f'#finding-{fid}')
    a = page(ca)
    assert 'No remediation plan yet' not in a and 'Bob' in a and 'patching' in a
    assert 'Overdue' in a and 'In Progress' in a and 'Edit remediation' in a   # past deadline, not completed
    assert 'Old text' in page(cv) and 'Bob' in page(cv)                        # viewer sees it read-only

    # Invalid status is rejected; completing the remediation flips the finding to Remediated
    ca.post(f'/audits/{audit_id}/findings/{fid}/remediation', data={'status': 'Bogus'})
    ca.post(f'/audits/{audit_id}/findings/{fid}/remediation', data={'owner': 'Bob', 'deadline': '2000-01-01', 'status': 'Completed'})
    a = page(ca)
    assert 'Remediated' in a and 'Overdue' not in a

    # Edit finding (Auditor), validated
    ca.post(f'/audits/{audit_id}/findings/{fid}/edit', data={'type': 'Non-Conformity', 'severity': 'High', 'description': 'New text'})
    ca.post(f'/audits/{audit_id}/findings/{fid}/edit', data={'type': 'Nope', 'severity': 'High', 'description': 'bad'})
    with app.app_context():
        f = db.session.get(AuditFinding, fid)
        assert (f.type, f.severity, f.description) == ('Non-Conformity', 'High', 'New text')

    # Delete: Auditor refused, Admin allowed (and remediation goes with it)
    ca.post(f'/audits/{audit_id}/findings/{fid}/delete')
    with app.app_context():
        assert db.session.get(AuditFinding, fid) is not None
    assert 'Delete</button>' in page(cd)
    cd.post(f'/audits/{audit_id}/findings/{fid}/delete')
    with app.app_context():
        assert db.session.get(AuditFinding, fid) is None


def test_finding_status_can_be_set_directly_and_stays_consistent(app, tmp_path):
    from app.models import db, Audit, AuditFinding, Remediation
    org_id, admin_id = _make_org(app, 'Stat')
    audit_id, _ = _make_audit(app, org_id, tmp_path)
    viewer = _member(app, org_id, 'Viewer')
    with app.app_context():
        f = AuditFinding(audit_id=audit_id, type='Observation', severity='Low', description='x', status='Open')
        db.session.add(f)
        db.session.commit()
        fid = f.id
    c, cv = app.test_client(), app.test_client()
    _login(c, admin_id, org_id); _login(cv, viewer, org_id)
    st = lambda: (lambda f: (f.status, f.remediation.status if f.remediation else None))(db.session.get(AuditFinding, fid))
    count = lambda: db.session.get(Audit, audit_id).open_findings
    post = lambda cl, s: cl.post(f'/audits/{audit_id}/findings/{fid}/status', data={'status': s})

    with app.app_context():
        assert count() == 2                                   # fixture already has 1 open finding
    post(cv, 'Remediated')                                   # Viewer refused
    post(c, 'Bogus')                                         # invalid refused
    with app.app_context():
        assert st() == ('Open', None)
    post(c, 'In Progress')
    with app.app_context():
        assert st() == ('In Progress', None) and count() == 2
    c.post(f'/audits/{audit_id}/findings/{fid}/remediation', data={'owner': 'Bob', 'status': 'In Progress'})
    post(c, 'Remediated')                                    # existing plan follows the finding
    with app.app_context():
        assert st() == ('Remediated', 'Completed') and count() == 1
    post(c, 'Open')                                          # reopening un-completes the plan
    with app.app_context():
        assert st() == ('Open', 'In Progress') and count() == 2
    post(c, 'Risk Accepted')
    c.post(f'/audits/{audit_id}/findings/{fid}/remediation', data={'owner': 'Bob', 'status': 'Planned'})
    with app.app_context():
        assert st()[0] == 'Risk Accepted' and count() == 1   # remediation edits don't override it
    assert 'Risk Accepted' in c.get(f'/audits/{audit_id}').data.decode()
