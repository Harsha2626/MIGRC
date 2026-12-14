"""Deterministic, explainable vendor risk score (0-100, higher = riskier). No AI.

Weights (points added to the score; negative = mitigating). Score is clamped to 0-100.
    criticality          Low 5 | Medium 15 | High 28 | Critical 40
    never assessed       +30   (no completed assessment ever)
    latest verdict       Fail +25 | Needs Follow-up +12 | no verdict +10 | Pass 0
    not attested         +5    (latest completed assessment lacks vendor attestation)
    next_assessment      overdue +10 | missing +5
    blank responses      up to +10, proportional to unanswered questions on latest assessment
    certifications       -5 each listed in vendor.compliance, max -15
Tiers: Low <25, Medium <50, High <75, else Critical.
"""
from datetime import date

CRITICALITY_POINTS = {'Low': 5, 'Medium': 15, 'High': 28, 'Critical': 40}
NEVER_ASSESSED = 30
VERDICT_POINTS = {'Fail': 25, 'Needs Follow-up': 12, 'Pass': 0}
NO_VERDICT = 10
NOT_ATTESTED = 5
OVERDUE = 10
NO_NEXT_DATE = 5
BLANK_MAX = 10
CERT_EACH, CERT_MAX = 5, 15


def tier_for(score):
    return 'Low' if score < 25 else 'Medium' if score < 50 else 'High' if score < 75 else 'Critical'


def _latest_completed(vendor):
    done = [a for a in vendor.assessments if a.status == 'Completed']
    # ISO date strings sort lexically; id breaks ties.
    return max(done, key=lambda a: (a.completed_date or '', a.id), default=None)


def compute_vendor_risk(vendor):
    f = []
    crit = vendor.criticality if vendor.criticality in CRITICALITY_POINTS else 'Medium'
    f.append({'label': f'Criticality: {crit}', 'points': CRITICALITY_POINTS[crit]})

    latest = _latest_completed(vendor)
    if latest is None:
        f.append({'label': 'Never assessed', 'points': NEVER_ASSESSED})
    else:
        verdict = latest.verdict
        f.append({'label': f'Latest assessment verdict: {verdict or "none recorded"}',
                  'points': VERDICT_POINTS.get(verdict, NO_VERDICT)})
        f.append({'label': 'Latest assessment attested' if latest.attested_at else 'Latest assessment not attested by vendor',
                  'points': 0 if latest.attested_at else NOT_ATTESTED})
        total = latest.template.questions.count() if latest.template else 0
        answered = sum(1 for r in latest.responses if (r.answer_text or '').strip())
        blank = max(total - answered, 0)
        f.append({'label': f'Unanswered questions: {blank} of {total}',
                  'points': round(BLANK_MAX * blank / total) if total else 0})

    nxt = vendor.next_assessment
    if not nxt:
        f.append({'label': 'No next assessment scheduled', 'points': NO_NEXT_DATE})
    elif nxt < date.today().isoformat():
        f.append({'label': f'Reassessment overdue (due {nxt})', 'points': OVERDUE})
    else:
        f.append({'label': f'Reassessment scheduled ({nxt})', 'points': 0})

    certs = [c for c in (vendor.compliance or []) if str(c).strip()]
    f.append({'label': f'Certifications: {len(certs)}', 'points': -min(CERT_EACH * len(certs), CERT_MAX)})

    score = max(0, min(100, sum(x['points'] for x in f)))
    return {'score': score, 'tier': tier_for(score), 'factors': f}


def refresh_vendor_risk(vendor):
    """Set risk_score/risk_tier on the vendor. Caller commits."""
    r = compute_vendor_risk(vendor)
    vendor.risk_score, vendor.risk_tier = r['score'], r['tier']
    return r


def refresh_all(org_id):
    """Rescore every vendor of one organization and commit. Returns the count."""
    from app.models import db, Vendor
    vendors = Vendor.query.filter_by(organization_id=org_id).all()
    for v in vendors:
        refresh_vendor_risk(v)
    db.session.commit()
    return len(vendors)
