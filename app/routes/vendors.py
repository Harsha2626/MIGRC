import os
import secrets
from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, g, jsonify
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from app.models import (
    db, Vendor, VENDOR_REASSESSMENT_DAYS, QuestionnaireTemplate, QuestionnaireQuestion,
    VendorAssessment, VendorAssessmentResponse, Evidence,
)
from app.services.activity import log_activity
from app.services.csv_export import csv_response
from app.routes.vendor_portal import hash_token
from app.utils import allowed_file, require_permission

vendors_bp = Blueprint('vendors', __name__)

PORTAL_LINK_DAYS = 30
VENDOR_STATUSES = ['Pending', 'In Progress', 'Approved']


def _next_assessment_date(from_date=None):
    from_date = from_date or datetime.utcnow().date()
    return (from_date + timedelta(days=VENDOR_REASSESSMENT_DAYS)).strftime('%Y-%m-%d')


from app.services.vendor_risk import refresh_vendor_risk

CRITICALITIES = ('Low', 'Medium', 'High', 'Critical')


def _criticality(value, default='Medium'):
    return value if value in CRITICALITIES else default


@vendors_bp.route('/vendors')
@login_required
def vendors():
    if not g.current_org:
        flash('No active organization.', 'error')
        return redirect(url_for('main.dashboard'))
    all_vendors = Vendor.query.filter_by(organization_id=g.current_org.id).all()
    return render_template('vendors.html', page='vendors', vendors=all_vendors,
        vendor_dicts=[v.to_dict() for v in all_vendors], VENDOR_STATUSES=VENDOR_STATUSES)


@vendors_bp.route('/vendors/add', methods=['POST'])
@login_required
@require_permission('write')
def add_vendor():
    if not g.current_org:
        flash('No active organization.', 'error')
        return redirect(url_for('main.dashboard'))

    name = request.form.get('name', '').strip()
    status = request.form.get('status', 'Pending')

    if not name:
        flash('Vendor name is required.', 'error')
        return redirect(url_for('vendors.vendors'))

    if status not in VENDOR_STATUSES:
        status = 'Pending'

    today = datetime.utcnow().date()
    vendor = Vendor(
        name=name,
        category=request.form.get('category', ''),
        status=status,
        website=request.form.get('website', '').strip(),
        contact_name=request.form.get('contact_name', ''),
        contact_email=request.form.get('contact_email', ''),
        last_assessment=today.strftime('%Y-%m-%d'),
        next_assessment=_next_assessment_date(today),
        compliance=request.form.getlist('compliance'),
        criticality=_criticality(request.form.get('criticality')),
        organization_id=g.current_org.id,
    )
    db.session.add(vendor)
    refresh_vendor_risk(vendor)
    log_activity('created', 'Vendor', name)
    db.session.commit()

    flash(f'Vendor "{name}" added.', 'success')
    return redirect(url_for('vendors.vendors'))


@vendors_bp.route('/vendors/<int:vendor_id>')
@login_required
def vendor_detail(vendor_id):
    vendor = Vendor.query.filter_by(id=vendor_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    assessments = vendor.assessments.order_by(VendorAssessment.id.desc()).all()
    documents = vendor.documents.all()
    templates = QuestionnaireTemplate.query.filter_by(
        organization_id=g.current_org.id if g.current_org else -1
    ).order_by(QuestionnaireTemplate.name).all()

    return render_template('vendor_detail.html', page='vendors',
        vendor=vendor, assessments=assessments, documents=documents, templates=templates,
        now_utc=datetime.utcnow())


@vendors_bp.route('/vendors/<int:vendor_id>/edit', methods=['POST'])
@login_required
@require_permission('write')
def edit_vendor(vendor_id):
    vendor = Vendor.query.filter_by(id=vendor_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    name = request.form.get('name', '').strip()

    if not name:
        flash('Vendor name is required.', 'error')
        return redirect(url_for('vendors.vendors'))

    status = request.form.get('status', vendor.status)
    if status not in VENDOR_STATUSES:
        status = vendor.status

    vendor.name = name
    vendor.category = request.form.get('category', vendor.category)
    vendor.status = status
    vendor.website = request.form.get('website', vendor.website)
    vendor.contact_name = request.form.get('contact_name', vendor.contact_name)
    vendor.contact_email = request.form.get('contact_email', vendor.contact_email)
    vendor.compliance = request.form.getlist('compliance') or vendor.compliance
    vendor.criticality = _criticality(request.form.get('criticality'), vendor.criticality)
    refresh_vendor_risk(vendor)

    log_activity('updated', 'Vendor', name)
    db.session.commit()
    flash(f'Vendor "{name}" updated.', 'success')
    return redirect(url_for('vendors.vendors'))


@vendors_bp.route('/vendors/<int:vendor_id>/delete', methods=['POST'])
@login_required
@require_permission('delete')
def delete_vendor(vendor_id):
    vendor = Vendor.query.filter_by(id=vendor_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    name = vendor.name
    db.session.delete(vendor)
    log_activity('deleted', 'Vendor', name)
    db.session.commit()
    flash(f'Vendor "{name}" deleted.', 'info')
    return redirect(url_for('vendors.vendors'))


@vendors_bp.route('/vendors/export')
@login_required
def export_vendors():
    if not g.current_org:
        flash('No active organization.', 'error')
        return redirect(url_for('main.dashboard'))
    org_vendors = Vendor.query.filter_by(organization_id=g.current_org.id).all()
    rows = [(v.name, v.category, v.status, v.website, v.contact_name, v.contact_email, v.last_assessment, v.next_assessment) for v in org_vendors]
    return csv_response('vendors.csv', ['Name', 'Category', 'Status', 'Website', 'Contact Name', 'Contact Email', 'Last Assessment', 'Next Assessment'], rows)


# ---- QUESTIONNAIRE TEMPLATES ----

@vendors_bp.route('/vendors/questionnaires')
@login_required
def questionnaires():
    if not g.current_org:
        flash('No active organization.', 'error')
        return redirect(url_for('main.dashboard'))
    templates = QuestionnaireTemplate.query.filter_by(organization_id=g.current_org.id).order_by(QuestionnaireTemplate.name).all()
    return render_template('questionnaire_templates.html', page='vendors', templates=templates)


@vendors_bp.route('/vendors/questionnaires/add', methods=['POST'])
@login_required
@require_permission('write')
def add_questionnaire():
    if not g.current_org:
        flash('No active organization.', 'error')
        return redirect(url_for('main.dashboard'))

    name = request.form.get('name', '').strip()
    if not name:
        flash('Template name is required.', 'error')
        return redirect(url_for('vendors.questionnaires'))

    template = QuestionnaireTemplate(name=name, description=request.form.get('description', ''), organization_id=g.current_org.id)
    db.session.add(template)
    db.session.flush()

    questions = [q.strip() for q in request.form.get('questions', '').splitlines() if q.strip()]
    for i, q in enumerate(questions):
        db.session.add(QuestionnaireQuestion(template_id=template.id, question_text=q, order=i))

    log_activity('created', 'Vendor', name, f'{current_user.name} created questionnaire template "{name}" with {len(questions)} question(s)')
    db.session.commit()
    flash(f'Questionnaire "{name}" created with {len(questions)} question(s).', 'success')
    return redirect(url_for('vendors.questionnaires'))


@vendors_bp.route('/vendors/questionnaires/<int:template_id>/delete', methods=['POST'])
@login_required
@require_permission('delete')
def delete_questionnaire(template_id):
    template = QuestionnaireTemplate.query.filter_by(id=template_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    assessment_count = VendorAssessment.query.filter_by(template_id=template.id).count()
    if assessment_count:
        flash(
            f'Cannot delete "{template.name}" - {assessment_count} assessment(s) are using it. '
            'Delete those first.', 'error'
        )
        return redirect(url_for('vendors.questionnaires'))
    name = template.name
    db.session.delete(template)
    log_activity('deleted', 'Vendor', name, f'{current_user.name} deleted questionnaire template "{name}"')
    db.session.commit()
    flash(f'Questionnaire "{name}" deleted.', 'info')
    return redirect(url_for('vendors.questionnaires'))


# ---- VENDOR ASSESSMENTS ----

@vendors_bp.route('/vendors/<int:vendor_id>/assessments/send', methods=['POST'])
@login_required
@require_permission('write')
def send_assessment(vendor_id):
    vendor = Vendor.query.filter_by(id=vendor_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    template_id = request.form.get('template_id')
    template = QuestionnaireTemplate.query.filter_by(
        id=int(template_id), organization_id=g.current_org.id if g.current_org else -1
    ).first() if template_id else None

    if not template:
        flash('Please select a questionnaire template.', 'error')
        return redirect(url_for('vendors.vendor_detail', vendor_id=vendor_id))

    if not vendor.contact_email:
        flash(f'{vendor.name} has no contact email. Add one before sending an assessment.', 'error')
        return redirect(url_for('vendors.vendor_detail', vendor_id=vendor_id))

    assessment = VendorAssessment(
        vendor_id=vendor.id, template_id=template.id, status='Sent',
        sent_date=datetime.utcnow().strftime('%Y-%m-%d'),
    )
    db.session.add(assessment)
    log_activity('created', 'Vendor', vendor.name, f'{current_user.name} sent "{template.name}" assessment to {vendor.name}')
    db.session.flush()  # loads assessment.template, which the email body needs
    _issue_link(vendor, assessment)
    db.session.commit()
    return redirect(url_for('vendors.vendor_detail', vendor_id=vendor_id))


def _issue_link(vendor, assessment):
    """Rotate the portal token (old link dies), email it, flash the link if email can't be sent."""
    token = secrets.token_urlsafe(32)
    assessment.token_hash = hash_token(token)
    assessment.token_expires_at = datetime.utcnow() + timedelta(days=PORTAL_LINK_DAYS)
    assessment.sent_to_email = vendor.contact_email
    link = f"{(current_app.config.get('BASE_URL') or request.url_root).rstrip('/')}/vendor-portal/{token}"
    sent = False
    if current_app.config.get('MAIL_ENABLED') and current_app.config.get('BASE_URL'):
        from app.services.mail import send_vendor_email
        try:
            send_vendor_email(vendor.contact_email, f'Security questionnaire: {assessment.template.name}',
                f'Please complete the "{assessment.template.name}" security questionnaire using this secure link:\n\n{link}\n\n'
                f'The link expires in {PORTAL_LINK_DAYS} days and can be used until you submit your attestation.')
            sent = True
        except Exception:
            current_app.logger.exception('Failed to email vendor assessment link for vendor %s', vendor.id)
    if sent:
        flash(f'Assessment link emailed to {vendor.contact_email}.', 'success')
    else:
        flash(f'Email not sent. Share this link with {vendor.contact_email} manually (shown once): {link}', 'warning')


@vendors_bp.route('/vendors/<int:vendor_id>/assessments/<int:assessment_id>/resend', methods=['POST'])
@login_required
@require_permission('write')
def resend_assessment(vendor_id, assessment_id):
    vendor = Vendor.query.filter_by(id=vendor_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    assessment = vendor.assessments.filter_by(id=assessment_id).first_or_404()
    if assessment.attested_at or assessment.status == 'Completed':
        flash('This assessment is already completed.', 'error')
    elif not vendor.contact_email:
        flash(f'{vendor.name} has no contact email.', 'error')
    else:
        _issue_link(vendor, assessment)
        log_activity('updated', 'Vendor', vendor.name, f'{current_user.name} re-sent the assessment link to {vendor.name}')
        db.session.commit()
    return redirect(url_for('vendors.vendor_detail', vendor_id=vendor_id))


@vendors_bp.route('/vendors/<int:vendor_id>/assessments/<int:assessment_id>')
@login_required
def assessment_detail(vendor_id, assessment_id):
    vendor = Vendor.query.filter_by(id=vendor_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    assessment = vendor.assessments.filter_by(id=assessment_id).first_or_404()
    existing = {r.question_id: r.answer_text for r in assessment.responses}
    return render_template('vendor_assessment.html', page='vendors',
        assessment=assessment, existing=existing)


@vendors_bp.route('/vendors/<int:vendor_id>/assessments/<int:assessment_id>/ai-suggest', methods=['POST'])
@login_required
@require_permission('write')
def ai_suggest_assessment(vendor_id, assessment_id):
    """AI-drafted answers from this org's own published policies / approved evidence. Nothing
    is persisted: suggestions are rendered in-page as drafts (no schema change needed) and a
    human must click "accept" per question - which only fills the textarea - then save."""
    from app.services.ai_questionnaire import suggest_answers
    vendor = Vendor.query.filter_by(id=vendor_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    assessment = vendor.assessments.filter_by(id=assessment_id).first_or_404()
    if assessment.status == 'Completed':
        flash('This assessment is already completed.', 'error')
        return redirect(url_for('vendors.assessment_detail', vendor_id=vendor_id, assessment_id=assessment_id))
    suggestions = suggest_answers(assessment, g.current_org.id)
    if suggestions:
        flash(f'AI drafted {len(suggestions)} suggestion(s). Review each one - nothing is saved until you accept and save.', 'info')
    else:
        flash('AI suggestions are unavailable right now (or nothing could be drafted). You can still answer manually.', 'warning')
    existing = {r.question_id: r.answer_text for r in assessment.responses}
    return render_template('vendor_assessment.html', page='vendors',
        assessment=assessment, existing=existing, suggestions=suggestions or {})


@vendors_bp.route('/ai/status')
@login_required
def ai_status():
    """Secret-free JSON: which AI model path is active (opencode-server vs cline-direct)."""
    from app.services.ai_dispatch import get_ai_status
    return jsonify(get_ai_status())


@vendors_bp.route('/vendors/<int:vendor_id>/assessments/<int:assessment_id>/respond', methods=['POST'])
@login_required
@require_permission('write')
def respond_assessment(vendor_id, assessment_id):
    vendor = Vendor.query.filter_by(id=vendor_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    assessment = vendor.assessments.filter_by(id=assessment_id).first_or_404()
    verdict = request.form.get('verdict')
    complete = request.form.get('complete') == '1'

    for question in assessment.template.questions:
        answer = request.form.get(f'question_{question.id}', '').strip()
        response = VendorAssessmentResponse.query.filter_by(assessment_id=assessment.id, question_id=question.id).first()
        if response:
            response.answer_text = answer
        else:
            db.session.add(VendorAssessmentResponse(assessment_id=assessment.id, question_id=question.id, answer_text=answer))

    assessment.reviewer_notes = request.form.get('reviewer_notes', '')

    if complete:
        assessment.status = 'Completed'
        assessment.verdict = verdict
        assessment.completed_date = datetime.utcnow().strftime('%Y-%m-%d')
        vendor.last_assessment = assessment.completed_date
        vendor.next_assessment = _next_assessment_date()
        log_activity('status_changed', 'Vendor', vendor.name,
            f'{current_user.name} completed the assessment for {vendor.name} ({verdict})')
    else:
        assessment.status = 'In Progress'
        log_activity('updated', 'Vendor', vendor.name, f'{current_user.name} saved progress on {vendor.name}\'s assessment')

    refresh_vendor_risk(vendor)
    db.session.commit()
    flash('Assessment saved.' if not complete else f'Assessment completed with verdict: {verdict}.', 'success')
    return redirect(url_for('vendors.vendor_detail', vendor_id=vendor_id))


# ---- VENDOR DOCUMENTS (reuses Evidence) ----

@vendors_bp.route('/vendors/<int:vendor_id>/documents/upload', methods=['POST'])
@login_required
@require_permission('write')
def upload_vendor_document(vendor_id):
    vendor = Vendor.query.filter_by(id=vendor_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    file = request.files.get('file')
    title = request.form.get('title', '').strip() or f'Document for {vendor.name}'

    if not file or file.filename == '':
        flash('Please select a file to upload.', 'error')
        return redirect(url_for('vendors.vendor_detail', vendor_id=vendor_id))

    if not allowed_file(file.filename):
        flash('File type not allowed. Use: pdf, png, jpg, csv, xlsx, doc, docx', 'error')
        return redirect(url_for('vendors.vendor_detail', vendor_id=vendor_id))

    filename = secure_filename(file.filename)
    timestamp = datetime.utcnow().strftime('%Y%m%d%H%M%S')
    unique_filename = f'{timestamp}_{filename}'
    file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
    file.save(file_path)

    doc = Evidence(
        title=title,
        file_path=unique_filename,
        file_name=filename,
        file_type=filename.rsplit('.', 1)[1].lower() if '.' in filename else '',
        file_size=os.path.getsize(file_path),
        source_type='Vendor Document',
        uploaded_by_id=current_user.id,
        vendor_id=vendor.id,
        status='Approved',
    )
    db.session.add(doc)
    log_activity('uploaded', 'Vendor', vendor.name, f'{current_user.name} uploaded "{title}" for vendor {vendor.name}')
    db.session.commit()
    flash(f'Document "{title}" uploaded.', 'success')
    return redirect(url_for('vendors.vendor_detail', vendor_id=vendor_id))


@vendors_bp.route('/vendors/<int:vendor_id>/documents/<int:evidence_id>/delete', methods=['POST'])
@login_required
@require_permission('delete')
def delete_vendor_document(vendor_id, evidence_id):
    vendor = Vendor.query.filter_by(id=vendor_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    doc = Evidence.query.filter_by(id=evidence_id, vendor_id=vendor.id).first_or_404()
    file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], doc.file_path) if doc.file_path else None
    if file_path and os.path.exists(file_path):
        os.remove(file_path)
    title = doc.title
    vendor = doc.vendor
    db.session.delete(doc)
    log_activity('deleted', 'Vendor', vendor.name if vendor else '', f'{current_user.name} deleted document "{title}"')
    db.session.commit()
    flash(f'Document "{title}" deleted.', 'info')
    return redirect(url_for('vendors.vendor_detail', vendor_id=vendor_id))
