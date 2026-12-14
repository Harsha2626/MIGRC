"""Structured audit evidence package: report + index/findings CSVs + evidence files + SHA-256 manifest. Pure DB + filesystem."""
import csv
import hashlib
import io
import os
import zipfile
from collections import defaultdict
from datetime import datetime

from werkzeug.utils import secure_filename

from app.models import AuditEvidence, AuditFinding
from app.services.csv_export import sanitize_cell
from app.services.pdf_reports import build_audit_report_pdf

INDEX_HEADER = ['Evidence ID', 'Control', 'Control title', 'Audit status', 'File', 'SHA-256', 'Human status',
                'AI verdict', 'AI confidence', 'Open AI gaps', 'Collected at']
FINDINGS_HEADER = ['Control', 'Type', 'Severity', 'Status', 'Description', 'Remediation']


def _csv(header, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows([[sanitize_cell(c) for c in r] for r in rows])
    return buf.getvalue().encode('utf-8')


def build_audit_package(audit, upload_folder):
    """Return (zip_bytes, manifest_sha256_hex)."""
    evidence_items = audit.evidence_items.order_by(AuditEvidence.id).all()
    findings = audit.finding_items.order_by(AuditFinding.created_at).all()
    files = {}  # path in zip -> bytes
    counters = defaultdict(int)
    rows = []
    for ae in evidence_items:
        code = ae.control.code if ae.control else str(ae.control_id)
        base = f'AUD{audit.id}-{secure_filename(code) or ae.control_id}'  # safe folder name; keyed here so same-code controls stay unique
        counters[base] += 1
        eid = f'{base}-{counters[base]:02d}'
        ev = ae.evidence
        if ev is not None and ev.organization_id != audit.organization_id:
            ev = None  # never leak another org's (or ownerless) evidence
        sha = ''
        if ev is not None and ev.file_path:
            root = os.path.realpath(upload_folder)
            path = os.path.realpath(os.path.join(root, ev.file_path))
            name = secure_filename(ev.file_name or ev.file_path)
            if name and path.startswith(root + os.sep) and os.path.isfile(path):
                with open(path, 'rb') as fh:
                    data = fh.read()
                files[f'{eid}/{name}'] = data
                sha = hashlib.sha256(data).hexdigest()
        rows.append([eid, code, ae.control.title if ae.control else '', ae.status or 'Missing',
                     (ev.file_name or '') if ev else '', sha, ev.status if ev else '',
                     (ev.ai_suggested_status or '') if ev else '',
                     ev.ai_confidence if ev and ev.ai_confidence is not None else '',
                     ev.open_gap_count if ev else '',
                     ae.collected_at.isoformat(sep=' ', timespec='seconds') if ae.collected_at else ''])
    frows = [[f.control.code if f.control else '', f.type, f.severity, f.status, f.description or '',
              (f.remediation.notes or f.remediation.status or '') if f.remediation else ''] for f in findings]

    files['audit_report.pdf'] = build_audit_report_pdf(audit, evidence_items, findings)
    files['index.csv'] = _csv(INDEX_HEADER, rows)
    files['findings.csv'] = _csv(FINDINGS_HEADER, frows)
    files['README.txt'] = (
        f'Audit evidence package\n======================\n'
        f'Audit:     {audit.name}\nFramework: {audit.framework or "-"}\nAuditor:   {audit.auditor or "-"}\n'
        f'Period:    {audit.start_date} to {audit.end_date}\n'
        f'Generated: {datetime.utcnow():%Y-%m-%d %H:%M:%S} UTC\n\n'
        'Contents: audit_report.pdf, index.csv (one row per control in scope), findings.csv, one folder per\n'
        'Evidence ID holding the evidence file, and MANIFEST.sha256.\n'
        'Controls with no evidence are listed in index.csv with status "Missing".\n\n'
        'Verify integrity after unzipping:\n    sha256sum -c MANIFEST.sha256\n'
        'The SHA-256 of MANIFEST.sha256 itself proves the whole package is unaltered.\n').encode('utf-8')

    manifest = ''.join(f'{hashlib.sha256(files[p]).hexdigest()}  {p}\n' for p in sorted(files)).encode('utf-8')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in sorted(files):
            z.writestr(p, files[p])
        z.writestr('MANIFEST.sha256', manifest)
    return buf.getvalue(), hashlib.sha256(manifest).hexdigest()
