from datetime import date, timedelta

from test_cli_jobs import app, _make_org  # noqa: F401  (app is a pytest fixture)


def test_risk_reassessment_notifies_once_and_skips_future(app):
    from app.models import db, Risk, Notification
    with app.app_context():
        org_id, _ = _make_org('orgr', 'Policy R')
        today = date.today()
        db.session.add_all([
            Risk(organization_id=org_id, title='Overdue', next_review=(today - timedelta(days=2)).isoformat()),
            Risk(organization_id=org_id, title='Soon', next_review=(today + timedelta(days=3)).isoformat()),
            Risk(organization_id=org_id, title='Later', next_review=(today + timedelta(days=60)).isoformat()),
            Risk(organization_id=org_id, title='Unscheduled'),
        ])
        db.session.commit()

    runner = app.test_cli_runner()
    assert runner.invoke(args=['run-daily-jobs']).exit_code == 0
    assert ' 0 notifications created' in runner.invoke(args=['run-daily-jobs']).output  # deduped

    with app.app_context():
        titles = [n.title for n in Notification.query.filter_by(organization_id=org_id)]
        assert 'Risk reassessment overdue: Overdue' in titles
        assert 'Risk reassessment due: Soon' in titles
        assert not any('Later' in t or 'Unscheduled' in t for t in titles)
