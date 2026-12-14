"""Unauthenticated, token-gated vendor questionnaire portal.

Security model: the emailed token is the only credential; only its sha256 is stored.
Unknown / expired / already-submitted / rotated tokens all render the same generic 404 page.
shortcut: no rate limiter exists in the app (no Flask-Limiter); 256-bit tokens make guessing
infeasible, add a limiter on this blueprint if one is introduced.
"""
import hashlib
from datetime import datetime

from flask import Blueprint, render_template, request, abort
from app.models import db, VendorAssessment, VendorAssessmentResponse, ActivityLog

vendor_portal_bp = Blueprint('vendor_portal', __name__)

MAX_ANSWER = 5000


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _load(token):
    # Lookup by unique-indexed hash of the presented token (no raw-token comparison needed).
    a = VendorAssessment.query.filter_by(token_hash=hash_token(token)).first()
    if (not a or a.attested_at or a.status == 'Completed'
            or not a.token_expires_at or a.token_expires_at < datetime.utcnow()):
        abort(404)
    return a


@vendor_portal_bp.after_request
def _no_cache(resp):
    # The secret lives in the URL path and the page holds saved answers.
    resp.headers['Cache-Control'] = 'no-store'
    resp.headers['Referrer-Policy'] = 'no-referrer'
    return resp


@vendor_portal_bp.errorhandler(404)
def _generic_404(_e):
    return render_template('vendor_portal.html', state='invalid'), 404


@vendor_portal_bp.route('/vendor-portal/<token>', methods=['GET', 'POST'])
def portal(token):
    a = _load(token)
    questions = a.template.questions.all()
    existing = {r.question_id: r.answer_text for r in a.responses}
    errors = []
    form = {}

    if request.method == 'POST':
        submit = request.form.get('action') == 'submit'
        for q in questions:
            existing[q.id] = request.form.get(f'question_{q.id}', '').strip()[:MAX_ANSWER]
        by = request.form.get('attested_by', '').strip()[:100]
        title = request.form.get('attested_title', '').strip()[:100]
        form = {'attested_by': by, 'attested_title': title, 'attest': request.form.get('attest')}
        if submit and not (request.form.get('attest') and by and title):
            errors.append('To submit, tick the attestation box and enter your name and title.')
        elif submit and not any(existing.values()):
            errors.append('Please answer at least one question before submitting.')
        else:
            rows = {r.question_id: r for r in a.responses}
            for q in questions:
                if q.id in rows:
                    rows[q.id].answer_text = existing[q.id]
                else:
                    db.session.add(VendorAssessmentResponse(assessment_id=a.id, question_id=q.id, answer_text=existing[q.id]))
            if submit:
                now = datetime.utcnow()
                a.attested_by, a.attested_title, a.attested_at = by, title, now
                a.status = 'Completed'  # verdict stays NULL for the human reviewer
                a.completed_date = now.strftime('%Y-%m-%d')
                db.session.add(ActivityLog(
                    organization_id=a.vendor.organization_id, action='status_changed', entity_type='Vendor',
                    entity_name=a.vendor.name,
                    description=f'{a.vendor.name} submitted and attested the "{a.template.name}" questionnaire via the vendor portal ({by}, {title})'[:300]))
                from app.services.vendor_risk import refresh_vendor_risk
                refresh_vendor_risk(a.vendor)
                db.session.commit()
                return render_template('vendor_portal.html', state='submitted')
            a.status = 'In Progress'
            db.session.commit()
            return render_template('vendor_portal.html', state='form', a=a, questions=questions,
                                   existing=existing, errors=[], form=form, saved=True)

    return render_template('vendor_portal.html', state='form', a=a, questions=questions,
                           existing=existing, errors=errors, form=form, saved=False)
