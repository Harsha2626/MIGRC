import hashlib
import os
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, Response, g
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from app.models import db, Audit, AuditEvidence, AuditFinding, Remediation, Framework, Control, Evidence, EvidenceMapping
from app.services.activity import log_activity
from app.services.notifications import notify_finding_assigned
from app.services.pdf_reports import build_audit_report_pdf
from app.services.audit_package import build_audit_package
from app.services.csv_export import csv_response
from app.utils import allowed_file, require_permission

audits_bp = Blueprint('audits', __name__)

FINDING_TYPES = ['Observation', 'Non-Conformity', 'Recommendation']
FINDING_SEVERITIES = ['Low', 'Medium', 'High', 'Critical']
REMEDIATION_STATUSES = ['Planned', 'In Progress', 'Completed']
FINDING_STATUSES = ['Open', 'In Progress', 'Remediated', 'Risk Accepted']


def _finding_url(audit_id, finding_id):
    return url_for('audits.audit_detail', audit_id=audit_id, _anchor=f'finding-{finding_id}')


@audits_bp.route('/audits')
@login_required
def audits():
    if not g.current_org:
        flash('No active organization.', 'error')
        return redirect(url_for('main.dashboard'))
    all_audits = Audit.query.filter_by(organization_id=g.current_org.id).all()
    # Frameworks/controls visible to this org: shared library + their own private additions.
    frameworks = Framework.visible_to(g.current_org.id).order_by(Framework.name).all()
    visible_fw_ids = [fw.id for fw in frameworks]
    all_controls = Control.query.filter(Control.framework_id.in_(visible_fw_ids)).order_by(Control.code).all()
    return render_template('audits.html', page='audits', audits=all_audits,
        frameworks=frameworks, all_controls=all_controls)


def _sync_from_compliance(audit):
    """Link evidence already mapped to each in-scope control (Compliance module) to audit rows that
    have none yet: prefer Approved, skip Rejected. Never overrides evidence linked by hand."""
    linked = 0
    for ae in audit.evidence_items.filter(AuditEvidence.evidence_id.is_(None)):
        mapped = [m.evidence for m in EvidenceMapping.for_org(audit.organization_id, ae.control_id).order_by(EvidenceMapping.id)]
        usable = [e for e in mapped if e.status != 'Rejected']
        best = next((e for e in usable if e.status == 'Approved'), usable[0] if usable else None)
        if best:
            ae.evidence_id, ae.status, ae.collected_at = best.id, 'Collected', datetime.utcnow()
            linked += 1
    return linked


@audits_bp.route('/audits/add', methods=['POST'])
@login_required
@require_permission('audit_write')
def add_audit():
    if not g.current_org:
        flash('No active organization.', 'error')
        return redirect(url_for('main.dashboard'))

    name = request.form.get('name', '').strip()
    framework_id = request.form.get('framework_id')
    control_ids = request.form.getlist('control_ids')

    if not name or not framework_id:
        flash('Audit name and framework are required.', 'error')
        return redirect(url_for('audits.audits'))

    framework = Framework.visible_to(g.current_org.id).filter_by(id=int(framework_id)).first()
    if not framework:
        flash('Invalid framework selected.', 'error')
        return redirect(url_for('audits.audits'))

    audit = Audit(
        name=name,
        framework=framework.name,
        auditor=request.form.get('auditor', ''),
        status='Scheduled',
        start_date=request.form.get('start_date', ''),
        end_date=request.form.get('end_date', ''),
        organization_id=g.current_org.id,
    )
    db.session.add(audit)
    db.session.flush()

    scope_controls = (
        [Control.query.filter_by(id=int(cid), framework_id=framework.id).first() for cid in control_ids] if control_ids
        else list(framework.controls)
    )
    for control in scope_controls:
        if control:
            db.session.add(AuditEvidence(audit_id=audit.id, control_id=control.id, status='Missing'))

    db.session.flush()
    prelinked = _sync_from_compliance(audit)
    log_activity('created', 'Audit', name, f'{current_user.name} created audit "{name}" scoped to {len(scope_controls)} control(s), {prelinked} pre-linked from Compliance evidence')
    db.session.commit()
    flash(f'Audit "{name}" created with {len(scope_controls)} control(s) in scope; {prelinked} already had evidence in Compliance.', 'success')
    return redirect(url_for('audits.audit_detail', audit_id=audit.id))


@audits_bp.route('/audits/<int:audit_id>')
@login_required
def audit_detail(audit_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    evidence_items = audit.evidence_items.order_by(AuditEvidence.id).all()

    # For each in-scope control, find already-uploaded Evidence mapped to it (for the "link existing" dropdown)
    existing_evidence_by_control = {}
    for item in evidence_items:
        mappings = EvidenceMapping.for_org(audit.organization_id, item.control_id).all()
        existing_evidence_by_control[item.control_id] = [m.evidence for m in mappings]

    findings = audit.finding_items.order_by(AuditFinding.created_at.desc()).all()
    visible_fw_ids = [fw.id for fw in Framework.visible_to(g.current_org.id).all()]
    all_controls = Control.query.filter(Control.framework_id.in_(visible_fw_ids)).order_by(Control.code).all()

    return render_template('audit_detail.html', page='audits',
        audit=audit, evidence_items=evidence_items,
        existing_evidence_by_control=existing_evidence_by_control,
        findings=findings, all_controls=all_controls, suggestions=suggest_findings(audit),
        today=datetime.utcnow().strftime('%Y-%m-%d'),
        finding_types=FINDING_TYPES, finding_severities=FINDING_SEVERITIES)


_AI_SEVERITY = {'Rejected': 'High', 'Needs Human Review': 'Medium'}  # anything else (e.g. Approved) -> Low


def suggest_findings(audit):
    """Proposed findings, derived from data already stored (no AI call): every open AI gap on a
    control's linked evidence, plus controls with no evidence at all. Excludes proposals already
    logged. `key` is a stable hash so the accept route can recompute and match, never trusting
    client-supplied text."""
    existing = {f.description for f in audit.finding_items}
    out = []
    for ae in audit.evidence_items.order_by(AuditEvidence.id):
        ev = ae.evidence if ae.evidence and ae.evidence.organization_id == audit.organization_id else None
        if ev is None:
            items = [('Non-Conformity', 'High', f'{ae.control.code}: no evidence collected for "{ae.control.title}".')]
        else:
            verdict = ev.ai_suggested_status
            items = [('Non-Conformity' if verdict == 'Rejected' else 'Observation', _AI_SEVERITY.get(verdict, 'Low'),
                      f'{ae.control.code}: {g["gap"]}' + (f' Suggested action: {g["suggestion"]}' if g.get('suggestion') else '')
                      + f' [AI evidence review of "{ev.title}"]')
                     for g in ev.gaps if g.get('state') == 'open']
        for typ, sev, desc in items:
            if desc not in existing:
                out.append({'key': hashlib.sha1(f'{ae.control_id}|{desc}'.encode()).hexdigest()[:16],
                            'control_id': ae.control_id, 'control': ae.control.code,
                            'type': typ, 'severity': sev, 'description': desc})
    return out


@audits_bp.route('/audits/<int:audit_id>/findings/accept-suggested', methods=['POST'])
@login_required
@require_permission('audit_write')
def accept_suggested_findings(audit_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    chosen = set(request.form.getlist('keys'))
    n = 0
    for p in suggest_findings(audit):
        if p['key'] in chosen:
            db.session.add(AuditFinding(audit_id=audit.id, control_id=p['control_id'], type=p['type'],
                                        severity=p['severity'], description=p['description'], status='Open'))
            n += 1
    if n:
        log_activity('created', 'Audit', audit.name, f'{current_user.name} logged {n} finding(s) from AI suggestions on audit "{audit.name}"')
    db.session.commit()
    flash(f'{n} finding(s) logged from AI suggestions.' if n else 'No suggestions were selected.', 'success' if n else 'info')
    return redirect(url_for('audits.audit_detail', audit_id=audit_id, _anchor='findings'))


@audits_bp.route('/audits/<int:audit_id>/status', methods=['POST'])
@login_required
@require_permission('audit_write')
def update_audit_status(audit_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    target = request.form.get('status')

    if target != audit.next_status:
        flash('Invalid status transition.', 'error')
        return redirect(url_for('audits.audit_detail', audit_id=audit.id))

    audit.status = target
    log_activity('status_changed', 'Audit', audit.name, f'{current_user.name} moved audit "{audit.name}" to {target}')
    db.session.commit()
    flash(f'Audit moved to {target}.', 'success')
    return redirect(url_for('audits.audit_detail', audit_id=audit.id))


@audits_bp.route('/audits/<int:audit_id>/sync-evidence', methods=['POST'])
@login_required
@require_permission('audit_write')
def sync_evidence(audit_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    n = _sync_from_compliance(audit)
    log_activity('status_changed', 'Audit', audit.name, f'{current_user.name} synced {n} evidence item(s) from Compliance into audit "{audit.name}"')
    db.session.commit()
    flash(f'{n} control(s) linked to evidence from Compliance.' if n else 'Nothing new to link - no unlinked control has evidence in Compliance.', 'success' if n else 'info')
    return redirect(url_for('audits.audit_detail', audit_id=audit_id))


@audits_bp.route('/audits/<int:audit_id>/evidence/<int:evidence_id>/toggle', methods=['POST'])
@login_required
@require_permission('audit_write')
def toggle_evidence(audit_id, evidence_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    evidence = audit.evidence_items.filter_by(id=evidence_id).first_or_404()
    if evidence.status == 'Collected':
        evidence.status = 'Missing'
        evidence.collected_at = None
        evidence.evidence_id = None
    else:
        evidence.status = 'Collected'
        evidence.collected_at = datetime.utcnow()

    log_activity('status_changed', 'Audit', evidence.audit.name,
        f'Evidence for {evidence.control.code} marked as {evidence.status} on audit "{evidence.audit.name}"')
    db.session.commit()
    flash(f'Evidence for {evidence.control.code} marked as {evidence.status}.', 'success')
    return redirect(url_for('audits.audit_detail', audit_id=audit_id))


@audits_bp.route('/audits/<int:audit_id>/evidence/<int:evidence_id>/link', methods=['POST'])
@login_required
@require_permission('audit_write')
def link_evidence(audit_id, evidence_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    audit_evidence = audit.evidence_items.filter_by(id=evidence_id).first_or_404()
    source_evidence_id = request.form.get('evidence_id')

    evidence = Evidence.query.filter_by(id=int(source_evidence_id), organization_id=g.current_org.id).first() if source_evidence_id else None
    if not evidence:
        flash('Please select an evidence file to link.', 'error')
        return redirect(url_for('audits.audit_detail', audit_id=audit_id))

    audit_evidence.evidence_id = evidence.id
    audit_evidence.status = 'Collected'
    audit_evidence.collected_at = datetime.utcnow()

    log_activity('status_changed', 'Audit', audit_evidence.audit.name,
        f'{current_user.name} linked evidence "{evidence.title}" to {audit_evidence.control.code} on audit "{audit_evidence.audit.name}"')
    db.session.commit()
    flash(f'Linked "{evidence.title}" to {audit_evidence.control.code}.', 'success')
    return redirect(url_for('audits.audit_detail', audit_id=audit_id))


@audits_bp.route('/audits/<int:audit_id>/evidence/<int:evidence_id>/upload', methods=['POST'])
@login_required
@require_permission('audit_write')
def upload_audit_evidence(audit_id, evidence_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    audit_evidence = audit.evidence_items.filter_by(id=evidence_id).first_or_404()
    file = request.files.get('file')
    title = request.form.get('title', '').strip() or f'Evidence for {audit_evidence.control.code}'

    if not file or file.filename == '':
        flash('Please select a file to upload.', 'error')
        return redirect(url_for('audits.audit_detail', audit_id=audit_id))

    if not allowed_file(file.filename):
        flash('File type not allowed. Use: pdf, png, jpg, csv, xlsx, doc, docx', 'error')
        return redirect(url_for('audits.audit_detail', audit_id=audit_id))

    filename = secure_filename(file.filename)
    timestamp = datetime.utcnow().strftime('%Y%m%d%H%M%S')
    unique_filename = f'{timestamp}_{filename}'
    file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
    file.save(file_path)

    evidence = Evidence(
        organization_id=g.current_org.id,
        title=title,
        file_path=unique_filename,
        file_name=filename,
        file_type=filename.rsplit('.', 1)[1].lower() if '.' in filename else '',
        file_size=os.path.getsize(file_path),
        source_type='Manual Upload',
        uploaded_by_id=current_user.id,
        status='Approved',
    )
    db.session.add(evidence)
    db.session.flush()

    db.session.add(EvidenceMapping(evidence_id=evidence.id, control_id=audit_evidence.control_id))
    audit_evidence.evidence_id = evidence.id
    audit_evidence.status = 'Collected'
    audit_evidence.collected_at = datetime.utcnow()

    log_activity('uploaded', 'Evidence', title,
        f'{current_user.name} uploaded "{title}" for {audit_evidence.control.code} on audit "{audit_evidence.audit.name}"')
    db.session.commit()
    flash(f'Evidence uploaded for {audit_evidence.control.code}.', 'success')
    return redirect(url_for('audits.audit_detail', audit_id=audit_id))


@audits_bp.route('/audits/<int:audit_id>/findings/add', methods=['POST'])
@login_required
@require_permission('audit_write')
def add_finding(audit_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    description = request.form.get('description', '').strip()
    if not description:
        flash('Finding description is required.', 'error')
        return redirect(url_for('audits.audit_detail', audit_id=audit_id))

    control_id = request.form.get('control_id')
    control_id_int = None
    if control_id:
        try:
            control_id_int = int(control_id)
        except ValueError:
            control_id_int = None
        visible_fw_ids = [fw.id for fw in Framework.visible_to(audit.organization_id).all()]
        if control_id_int is None or not Control.query.filter(
                Control.id == control_id_int, Control.framework_id.in_(visible_fw_ids)).first():
            flash('Invalid control selected.', 'error')
            return redirect(url_for('audits.audit_detail', audit_id=audit_id))
    finding = AuditFinding(
        audit_id=audit.id,
        control_id=control_id_int,
        type=request.form.get('type', 'Observation'),
        severity=request.form.get('severity', 'Medium'),
        description=description,
        status='Open',
    )
    db.session.add(finding)
    log_activity('created', 'Audit', audit.name, f'{current_user.name} logged a finding on audit "{audit.name}": {description[:80]}')
    db.session.commit()
    notify_finding_assigned(finding)
    flash('Finding logged.', 'success')
    return redirect(url_for('audits.audit_detail', audit_id=audit_id, _anchor='findings'))


@audits_bp.route('/audits/<int:audit_id>/findings/<int:finding_id>/remediation', methods=['POST'])
@login_required
@require_permission('audit_write')
def save_remediation(audit_id, finding_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    finding = audit.finding_items.filter_by(id=finding_id).first_or_404()
    status = request.form.get('status', 'Planned')
    if status not in REMEDIATION_STATUSES:
        flash('Invalid remediation status.', 'error')
        return redirect(_finding_url(audit_id, finding_id))

    if finding.remediation:
        remediation = finding.remediation
    else:
        remediation = Remediation(finding_id=finding.id)
        db.session.add(remediation)

    remediation.owner = request.form.get('owner', '')
    remediation.deadline = request.form.get('deadline', '')
    remediation.status = status
    remediation.notes = request.form.get('notes', '')
    if status == 'Completed':
        remediation.completed_at = datetime.utcnow()
    if finding.status != 'Risk Accepted':  # a deliberate risk acceptance is not overridden by remediation edits
        finding.status = {'Completed': 'Remediated', 'In Progress': 'In Progress'}.get(status, 'Open')

    log_activity('status_changed', 'Audit', finding.audit.name,
        f'{current_user.name} set remediation for a finding on audit "{finding.audit.name}" to {status}')
    db.session.commit()
    flash(f'Remediation saved - status: {status}.' + (' Finding marked Remediated.' if status == 'Completed' and finding.status == 'Remediated' else ''), 'success')
    return redirect(_finding_url(audit_id, finding_id))


@audits_bp.route('/audits/<int:audit_id>/findings/<int:finding_id>/status', methods=['POST'])
@login_required
@require_permission('audit_write')
def set_finding_status(audit_id, finding_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    finding = audit.finding_items.filter_by(id=finding_id).first_or_404()
    status = request.form.get('status')
    if status not in FINDING_STATUSES:
        flash('Invalid finding status.', 'error')
        return redirect(_finding_url(audit_id, finding_id))
    finding.status = status
    r = finding.remediation  # keep an existing remediation plan consistent with the new status
    if r and status == 'Remediated' and r.status != 'Completed':
        r.status, r.completed_at = 'Completed', datetime.utcnow()
    elif r and status in ('Open', 'In Progress') and r.status == 'Completed':
        r.status, r.completed_at = 'In Progress', None
    log_activity('status_changed', 'Audit', audit.name, f'{current_user.name} set a finding on audit "{audit.name}" to {status}')
    db.session.commit()
    flash(f'Finding status set to {status}.', 'success')
    return redirect(_finding_url(audit_id, finding_id))


@audits_bp.route('/audits/<int:audit_id>/findings/<int:finding_id>/edit', methods=['POST'])
@login_required
@require_permission('audit_write')
def edit_finding(audit_id, finding_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    finding = audit.finding_items.filter_by(id=finding_id).first_or_404()
    description = request.form.get('description', '').strip()
    ftype, severity = request.form.get('type'), request.form.get('severity')
    if not description or ftype not in FINDING_TYPES or severity not in FINDING_SEVERITIES:
        flash('A description, a valid type and a valid severity are required.', 'error')
        return redirect(_finding_url(audit_id, finding_id))
    finding.description, finding.type, finding.severity = description, ftype, severity
    log_activity('updated', 'Audit', audit.name, f'{current_user.name} edited a finding on audit "{audit.name}": {description[:80]}')
    db.session.commit()
    flash('Finding updated.', 'success')
    return redirect(_finding_url(audit_id, finding_id))


@audits_bp.route('/audits/<int:audit_id>/findings/<int:finding_id>/delete', methods=['POST'])
@login_required
@require_permission('delete')
def delete_finding(audit_id, finding_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    finding = audit.finding_items.filter_by(id=finding_id).first_or_404()
    log_activity('deleted', 'Audit', audit.name, f'{current_user.name} deleted a finding from audit "{audit.name}": {(finding.description or "")[:80]}')
    db.session.delete(finding)  # remediation cascades
    db.session.commit()
    flash('Finding deleted.', 'success')
    return redirect(url_for('audits.audit_detail', audit_id=audit_id, _anchor='findings'))


@audits_bp.route('/audits/<int:audit_id>/report')
@login_required
def audit_report(audit_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    evidence_items = audit.evidence_items.order_by(AuditEvidence.id).all()
    findings = audit.finding_items.order_by(AuditFinding.created_at).all()
    return render_template('audit_report.html', audit=audit, evidence_items=evidence_items, findings=findings)


@audits_bp.route('/audits/<int:audit_id>/report.pdf')
@login_required
def audit_report_pdf(audit_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    evidence_items = audit.evidence_items.order_by(AuditEvidence.id).all()
    findings = audit.finding_items.order_by(AuditFinding.created_at).all()
    pdf_bytes = build_audit_report_pdf(audit, evidence_items, findings)
    filename = f"{audit.name.replace(' ', '_')}_report.pdf"
    return Response(pdf_bytes, mimetype='application/pdf',
        headers={'Content-Disposition': f'attachment; filename={filename}'})


@audits_bp.route('/audits/<int:audit_id>/package.zip')
@login_required
def audit_package_zip(audit_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    zip_bytes, digest = build_audit_package(audit, current_app.config['UPLOAD_FOLDER'])
    log_activity('exported', 'Audit', audit.name, f'{current_user.name} exported evidence package (manifest sha256 {digest})')
    db.session.commit()
    return Response(zip_bytes, mimetype='application/zip',
        headers={'Content-Disposition': f'attachment; filename={secure_filename(audit.name) or "audit"}_evidence_package.zip',
                 'X-Package-SHA256': digest})


@audits_bp.route('/audits/export')
@login_required
def export_audits():
    if not g.current_org:
        flash('No active organization.', 'error')
        return redirect(url_for('main.dashboard'))
    rows = [(a.name, a.framework, a.auditor, a.status, a.start_date, a.end_date, a.evidence_collected, a.evidence_total, a.findings) for a in Audit.query.filter_by(organization_id=g.current_org.id).all()]
    return csv_response('audits.csv', ['Name', 'Framework', 'Auditor', 'Status', 'Start Date', 'End Date', 'Evidence Collected', 'Evidence Total', 'Findings'], rows)


@audits_bp.route('/audits/<int:audit_id>/delete', methods=['POST'])
@login_required
@require_permission('delete')
def delete_audit(audit_id):
    audit = Audit.query.filter_by(id=audit_id, organization_id=g.current_org.id if g.current_org else -1).first_or_404()
    name = audit.name
    db.session.delete(audit)
    log_activity('deleted', 'Audit', name)
    db.session.commit()
    flash(f'Audit "{name}" deleted.', 'info')
    return redirect(url_for('audits.audits'))
