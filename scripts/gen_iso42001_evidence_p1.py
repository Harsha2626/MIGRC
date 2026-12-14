"""ISO/IEC 42001:2023 (AIMS) evidence for the Maritime Services TEST org: clauses 4-10 + risk/objectives/incident/human-oversight.

Usage: python scripts/gen_iso42001_evidence_p1.py <out_dir>  -> files + manifest.json (2 per control)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_iso_evidence import pdf, dcx, xlsx, csvf, meta, shot  # noqa: E402

CISO, CEO = 'Priya Nair (CISO)', 'Daniel Tan (CEO)'
CTO, ITM, HR = 'Marcus Lee (CTO)', 'Aisha Rahman (IT Manager)', 'Grace Lim (HR Lead)'
CONTROLS = {
    'ISO42001-C4': ('Context of the Organization', 'Understand the organization, interested parties, AIMS scope and AI role (clauses 4.1-4.4).'),
    'ISO42001-C5': ('Leadership and AI Policy', 'Top management commitment, AI policy and AIMS roles and authorities (clauses 5.1-5.3).'),
    'ISO42001-C6': ('Planning (Risk, Opportunity, Objectives)', 'AI risk assessment, AI system impact assessment, treatment and AI objectives (clause 6).'),
    'ISO42001-C7': ('Support (Resources, Competence, Awareness)', 'Resources, competence, awareness, communication and documented information (clause 7).'),
    'ISO42001-C8': ('Operational Planning and Control', 'Operational control of AI systems across the lifecycle, risk treatment and impact assessment execution (clause 8).'),
    'ISO42001-C9': ('Performance Evaluation', 'Monitoring, measurement, internal audit and management review of the AIMS (clause 9).'),
    'ISO42001-C10': ('Improvement', 'Continual improvement, nonconformity and corrective action (clause 10).'),
    'ISO42001-RiskSources': ('AI-Specific Risk Source Identification', 'Identify AI-specific risk sources: data quality, bias, drift, opacity, misuse, third-party models (Annex C).'),
    'ISO42001-Objectives': ('AI Objectives and Organizational Measurement', 'AI objectives (fairness, transparency, robustness, safety) with measurable targets and monitoring (Annex C).'),
    'ISO42001-Incident': ('AI Incident Management', 'Detect, report, triage, resolve and learn from AI system incidents and harmful outputs.'),
    'ISO42001-HumanOv': ('Human Oversight of AI Systems', 'Defined human oversight, override and escalation for AI-assisted decisions.'),
}
AWS = ['Dashboard', 'Models', 'Monitoring', 'Reports', 'Settings']


def S(h, *lines):
    return (h, list(lines))


def build(out):
    os.makedirs(out, exist_ok=True)
    M = []

    def add(code, tag, title, ext, writer, expect, src='Manual Upload'):
        fname = f"{code.replace('-', '_')}_{tag}.{ext}"
        writer(os.path.join(out, fname))
        M.append(dict(code=code, title=title, desc=CONTROLS[code][1], file=fname, source=src, expect=expect, extra=[]))

    def doc(code, tag, title, ext, head, secs, expect):
        w = pdf if ext == 'pdf' else dcx
        add(code, tag, title, ext, lambda p: w(p, title, head, secs), expect)

    def tab(code, tag, title, ext, header, rows, expect):
        w = xlsx if ext == 'xlsx' else csvf
        add(code, tag, title, ext, lambda p: w(p, header, rows), expect)

    def img(code, tag, title, ext, expect, *a, **k):
        add(code, tag, title, ext, lambda p: shot(p, *a, fmt=ext if ext == 'jpg' else None, **k), expect, src='Integration')

    A, R = 'Approved', 'Rejected'

    # ---------------- C4
    doc('ISO42001-C4', 'pass', 'AIMS Context, Interested Parties and Scope Statement 2026', 'pdf', meta('AIMS-CTX-01', CISO, CEO, '1.1', '2026-02-18'), [
        S('Organizational role (4.1)', 'Maritime Services acts as AI developer and AI provider for MarineOps (ETA prediction model, predictive-maintenance model) and as AI user of a third-party LLM (support assistant on AWS Bedrock, ap-southeast-1). Issues: MPA maritime AI guidance 2026-02, PDPA, customer AI due-diligence questionnaires (9 received in 2025).'),
        S('Interested parties (4.2)', 'Charterers and fleet operators (explainability of ETA/maintenance outputs, SLA), vessel crews (alert fatigue, safety), MPA and PDPC (regulatory), AWS and the LLM vendor (shared responsibility), employees (62), insurers.'),
        S('AIMS scope (4.3)', 'In scope: AI-001 ETA Prediction v3.2, AI-002 Predictive Maintenance v2.4, AI-003 Support Assistant (LLM, RAG over help-centre), the MLOps platform (MLflow, SageMaker) and data pipelines in AWS production account 4412. Excluded with justification: vessel-side OT and customer-owned analytics. AI system inventory: 3 production systems, 2 under evaluation (AI-004 fuel-optimisation pilot, AI-005 document classifier).'),
        S('AIMS processes (4.4)', 'AI lifecycle governance integrated with ISMS Management Review; AI Governance Board meets monthly.'),
        S('Approval', 'Approved by Daniel Tan (CEO) and Priya Nair (CISO), 2026-02-18, minutes AIGB-2026-02.')], A)
    doc('ISO42001-C4', 'fail', 'AI Strategy Notes', 'docx', meta('AIMS-CTX-00', CTO, '(none)', '0.2', '2025-03-10'), [
        S('Summary', 'The company uses machine learning to improve the product and plans to add more AI features. AI is important to our customers.'),
        S('Scope', 'Scope to be defined. Interested parties: [to be listed]. AI systems inventory: [pending].'),
        S('Status', 'Notes from CTO planning session. Not reviewed or approved. Not updated since March 2025.')], R)

    # ---------------- C5
    doc('ISO42001-C5', 'pass', 'Responsible AI Policy v1.0 with Acknowledgement Report', 'pdf', meta('POL-AI-01', CISO, CEO, '1.0', '2026-01-22'), [
        S('Policy statements', 'Maritime Services develops and uses AI systems that are fair, transparent, robust, safe, privacy-preserving and subject to human oversight. All AI systems must have a documented impact assessment before production release and an accountable owner.'),
        S('Objectives framework and commitments', 'Objectives are set annually (AIOBJ-2026-01..05), reviewed quarterly. Commitment to comply with PDPA, MPA guidance and customer contractual AI terms, and to continually improve the AIMS.'),
        S('Roles', 'AI Governance Board chaired by Marcus Lee (CTO); AIMS owner Priya Nair (CISO); model owners named per system in the AI inventory; Grace Lim (HR Lead) owns AI competence records.'),
        S('Communication', 'Published 2026-01-26. Acknowledgement report 2026-02-06: 62 of 62 employees and 5 of 5 contractors. Shared with customers via trust portal 2026-02-10.'),
        S('Approval', 'Signed Daniel Tan (CEO), 2026-01-22. Next review 2027-01-22.')], A)
    doc('ISO42001-C5', 'fail', 'AI Usage Guidelines (unsigned draft)', 'pdf', meta('POL-AI-00', CTO, '(not approved)', '0.4', '2025-06-12'), [
        S('Guidelines', 'Staff may use AI tools to be more productive. Be careful with confidential data. Use good judgement.'),
        S('Roles', 'Responsibilities for AI governance to be assigned.'),
        S('Approval', 'Approved by: ____________________   Date: __________')], R)

    # ---------------- C6
    tab('ISO42001-C6', 'pass', 'AI Risk Register and AI System Impact Assessment Summary 2026', 'xlsx',
        ['Risk ID', 'AI system', 'Risk / impact', 'Affected parties', 'Likelihood', 'Impact', 'Score', 'Treatment', 'Owner', 'Due', 'Status'],
        [['AIR-001', 'AI-001 ETA', 'Biased ETA error for Indian Ocean routes (MAPE 11.8% vs 6.1% overall)', 'Charterers', 3, 4, 12, 'Retrain with regional AIS data; fairness gate', CTO, '2026-05-30', 'Closed 2026-05-21'],
         ['AIR-002', 'AI-002 PdM', 'False negatives delay maintenance (recall 0.91, target 0.95)', 'Vessel crews, operators', 3, 5, 15, 'Threshold recalibration; human review of low-confidence', CTO, '2026-06-30', 'Closed 2026-06-24'],
         ['AIR-003', 'AI-003 LLM', 'Hallucinated or unsafe support answers; prompt injection', 'Customers', 4, 4, 16, 'RAG grounding, guardrails, red-team (212 prompts)', CISO, '2026-04-30', 'Closed 2026-04-27'],
         ['AIR-004', 'AI-003 LLM', 'Personal data sent to third-party model', 'Customers, employees', 2, 5, 10, 'PII redaction at gateway; DPA with vendor', CISO, '2026-03-31', 'Closed 2026-03-28'],
         ['AIR-005', 'AI-004 pilot', 'Model drift on fuel data', 'Operators', 3, 3, 9, 'Weekly PSI monitoring (alert > 0.2)', CTO, '2026-09-30', 'Open'],
         ['Approved', 'Risk assessment approved by Priya Nair (CISO) 2026-02-24; impact assessments AIA-001..003 signed Daniel Tan (CEO) 2026-03-02', '', '', '', '', '', '', '', '', '']], A)
    doc('ISO42001-C6', 'fail', 'AI Risk Assessment Template', 'docx', meta('AIMS-RISK-T', '[Owner name]', '[Approver name]', '[version]', '[date]'), [
        S('AI system', 'System name: [name]   Purpose: [describe]   Data used: [describe]'),
        S('Risks', 'Risk 1: [describe]   Likelihood: [1-5]   Impact: [1-5]   Treatment: [describe]',
          'Risk 2: [describe]   Likelihood: [1-5]   Impact: [1-5]   Treatment: [describe]'),
        S('Impact on individuals and society', '[Complete the AI system impact assessment. Delete these instructions.]'),
        S('Objectives', 'AI objectives: [to be defined]')], R)

    # ---------------- C7
    tab('ISO42001-C7', 'pass', 'AI Competence Matrix and Training Records 2026', 'xlsx',
        ['Role', 'Staff', 'Required competence', 'Training / evidence', 'Completed', 'Coverage', 'Reviewed by', 'Date'],
        [['ML engineers', 8, 'Bias testing, MLOps, model cards', 'Responsible AI Engineering (2 days)', 8, '100%', HR, '2026-04-08'],
         ['Support agents', 14, 'LLM assistant limits, escalation', 'AI Assistant Handling (2h e-learning)', 14, '100%', HR, '2026-04-08'],
         ['Product managers', 5, 'AI impact assessment', 'AIA workshop 2026-03-20', 5, '100%', HR, '2026-04-08'],
         ['All staff', 62, 'AI policy awareness', 'Responsible AI Policy briefing + quiz (pass mark 80%)', 60, '96.8%', HR, '2026-04-08'],
         ['AI Governance Board', 4, 'ISO 42001 lead implementer', 'ISO/IEC 42001 course, 2 certified', 2, '50%', HR, '2026-04-08']], A)
    tab('ISO42001-C7', 'fail', 'Staff Training Log', 'csv', ['Employee', 'Course', 'Date', 'Status'],
        [['Engineer 01', 'Security Awareness', '2024-02-12', 'Completed'], ['Engineer 02', 'Security Awareness', '2024-02-12', 'Completed'],
         ['Support 03', 'Security Awareness', '2024-02-14', 'Completed'], ['ML Engineer 04', 'Python for Data Science', '2023-11-02', 'Completed']], R)

    # ---------------- C8
    img('ISO42001-C8', 'pass', 'MLflow Model Registry - Production Stage Gates', 'png', A,
        'MLflow Model Registry', 'https://mlflow.maritimeservices.internal/#/models', '#0194e2', AWS,
        'Registered models - production (aws ap-southeast-1)',
        (['Model', 'Version', 'Stage', 'Impact assessment', 'Approved by', 'Status'], [230, 100, 140, 190, 230, 150]),
        [['eta-prediction', 'v3.2', 'Production', 'AIA-001 signed', 'Marcus Lee', 'Active'], ['predictive-maintenance', 'v2.4', 'Production', 'AIA-002 signed', 'Marcus Lee', 'Active'],
         ['support-assistant-rag', 'v1.5', 'Production', 'AIA-003 signed', 'Priya Nair', 'Active'], ['fuel-optimiser', 'v0.9', 'Staging', 'AIA-004 pending', 'n/a', 'Open']],
        banner='Promotion to Production requires impact assessment, fairness gate (max group gap 5pp) and CTO approval. 2026 promotions: 7 of 7 compliant.')
    doc('ISO42001-C8', 'fail', 'Model Release Checklist - Dev Environment', 'pdf', meta('AIMS-OPS-DEV', CTO, '(not approved)', '0.3', '2025-08-19'), [
        S('Scope', 'Applies to the development sandbox (dev-ml account 7781). Production release steps are handled by the engineering team.'),
        S('Checklist', '[x] Unit tests pass   [x] Notebook reviewed   [ ] Impact assessment attached   [ ] Bias evaluation   [ ] Rollback plan   [ ] Approver sign-off'),
        S('Notes', 'Eta-prediction v3.0 pushed manually to production on 2025-08-21 by a single engineer; no approval recorded.')], R)

    # ---------------- C9
    doc('ISO42001-C9', 'pass', 'AIMS Internal Audit Report and Management Review Minutes 2026', 'pdf', meta('AIMS-AUD-26', 'Internal Audit (Aisha Rahman, IT Manager, independent of AI delivery)', CEO, '1.0', '2026-09-30'), [
        S('Audit scope and method', 'Internal audit 2026-09-07 to 2026-09-18 against ISO/IEC 42001 clauses 4-10 and Annex A controls. 3 AI systems selected; 18 evidence items tested; 11 interviews.'),
        S('Results', '16 of 18 items conforming. 2 minor nonconformities: NC-AI-01 model card for AI-002 missing retraining date; NC-AI-02 drift alert acknowledgement exceeded 48h SLA twice (observed 61h, 53h). Opportunities for improvement: 3. Corrective actions logged CAR-AI-01..02, due 2026-11-15.'),
        S('Management review MR-AI-2026-03 (2026-09-24)', 'Inputs: audit results, objective performance (4 of 5 on target), incidents (5 YTD), stakeholder feedback, risk status. Decisions: add fairness KPI to board pack; fund 0.5 FTE for model monitoring.'),
        S('Approval', 'Chaired by Daniel Tan (CEO); signed Daniel Tan and Priya Nair, 2026-09-30.')], A)
    doc('ISO42001-C9', 'fail', 'AIMS Internal Audit Plan 2025', 'docx', meta('AIMS-AUD-25', CISO, CEO, '0.1', '2025-01-15'), [
        S('Plan', 'Internal audit of AI management planned for Q3 2025. Auditor: [to be assigned]. Criteria: ISO/IEC 42001.'),
        S('Status', 'Audit not conducted in 2025. No report issued. No management review held for the AIMS.')], R)

    # ---------------- C10
    tab('ISO42001-C10', 'pass', 'AIMS Corrective Action and Improvement Log 2026', 'xlsx',
        ['CAR ID', 'Source', 'Nonconformity / improvement', 'Root cause', 'Action', 'Owner', 'Opened', 'Closed', 'Effectiveness check'],
        [['CAR-AI-01', 'Internal audit 2026-09', 'AI-002 model card missing retraining date', 'Template lacked field', 'Template updated v1.3; 3 cards corrected', CTO, '2026-09-18', '2026-10-09', 'Re-test 2026-11-05: 3 of 3 cards complete'],
         ['CAR-AI-02', 'Internal audit 2026-09', 'Drift alert ack > 48h twice', 'Single on-call recipient', 'PagerDuty rota with backup; SLA 24h', ITM, '2026-09-18', '2026-10-14', 'Oct-Nov: 14 alerts, median ack 2.3h'],
         ['CAR-AI-03', 'Incident AII-2026-003', 'LLM answered outside knowledge base', 'Retrieval threshold 0.55', 'Raised to 0.72; refusal fallback', CISO, '2026-06-04', '2026-06-19', '212-prompt red-team: 0 unsafe answers'],
         ['Approved', 'Reviewed by Priya Nair (CISO) 2026-11-12', '', '', '', '', '', '', '']], A)
    tab('ISO42001-C10', 'fail', 'Corrective Action Tracker', 'csv', ['ID', 'Issue', 'Owner', 'Opened', 'Status', 'Action'],
        [['CA-01', 'No impact assessment for ETA model', 'CTO', '2025-02-03', 'Open', ''], ['CA-02', 'Model card missing', '', '2025-02-03', 'Open', ''],
         ['CA-03', 'Bias evaluation not performed', 'CTO', '2025-03-11', 'Open', 'TBD']], R)

    # ---------------- RiskSources
    doc('ISO42001-RiskSources', 'pass', 'AI Risk Source Catalogue and Data Quality Assessment 2026', 'pdf', meta('AIMS-RS-01', CISO, CTO, '1.2', '2026-03-09'), [
        S('Method', 'Workshop 2026-03-04 (CTO, CISO, 6 ML engineers, 2 support leads) using ISO/IEC 42001 Annex C risk sources and objectives, applied to AI-001..AI-004.'),
        S('Risk sources identified (14)', 'RS-01 training-data representativeness (AIS coverage: 7.9% of voyages Indian Ocean vs 19% of fleet); RS-02 label noise in maintenance work orders (est. 6.4% mislabelled from 500-record audit); RS-03 concept drift from seasonal weather; RS-04 sensor outliers; RS-05 third-party LLM opacity and model-version change; RS-06 prompt injection; RS-07 PII leakage; RS-08 automation bias by operators; RS-09 hallucination; RS-10 unfair performance across vessel classes; RS-11 supply-chain model licences; RS-12 over-reliance on single AIS feed; RS-13 misuse of outputs outside intended use; RS-14 lack of explainability.'),
        S('Linkage', 'Each source mapped to risk register entries AIR-001..AIR-009 and controls; reviewed on each new AI system and at least annually.'),
        S('Approval', 'Prepared by Marcus Lee (CTO); approved Priya Nair (CISO), 2026-03-09.')], A)
    doc('ISO42001-RiskSources', 'fail', 'AI Risk Notes', 'docx', meta('AIMS-RS-00', CTO, '(not approved)', '0.1', '2024-12-02'), [
        S('Risks', 'AI might make mistakes. The model could be wrong sometimes. We should watch for problems.'),
        S('Sources', 'Not yet identified. Data quality, bias, drift and third-party model risks to be considered.')], R)

    # ---------------- Objectives
    tab('ISO42001-Objectives', 'pass', 'AI Objectives Scorecard Q3 2026', 'xlsx',
        ['Objective ID', 'Objective', 'Metric', 'Target', 'Actual Q3 2026', 'Status', 'Owner', 'Reviewed'],
        [['AIOBJ-2026-01', 'Fair ETA predictions across route groups', 'Max MAPE gap between route groups', '<= 5 pp', '3.7 pp', 'Met', CTO, '2026-10-06'],
         ['AIOBJ-2026-02', 'Reliable maintenance alerts', 'PdM recall / precision', '>= 0.95 / >= 0.80', '0.96 / 0.83', 'Met', CTO, '2026-10-06'],
         ['AIOBJ-2026-03', 'Safe LLM assistant', 'Unsafe or ungrounded answers (n=1,200 reviewed)', '<= 1.0%', '0.6% (7)', 'Met', CISO, '2026-10-06'],
         ['AIOBJ-2026-04', 'Transparency', 'AI systems with published model card and user notice', '100%', '100% (3 of 3)', 'Met', CISO, '2026-10-06'],
         ['AIOBJ-2026-05', 'Timely drift response', 'Median drift alert acknowledgement', '<= 24 h', '31 h', 'Missed', ITM, '2026-10-06']], A)
    img('ISO42001-Objectives', 'fail', 'Grafana Model Monitoring - Dev Cluster Dashboard', 'png', R,
        'Grafana', 'https://grafana.maritimeservices.internal/d/ml-dev/model-metrics', '#f46800', AWS,
        'Model metrics (dev-ml, last updated 2025-04-02)',
        (['Panel', 'Metric', 'Target', 'Value', 'Status'], [280, 260, 180, 180, 180]),
        [['eta-prediction-dev', 'MAPE', 'not set', 'n/a', 'Failed'], ['pdm-dev', 'Recall', 'not set', 'n/a', 'Failed'], ['llm-assistant-dev', 'Unsafe answer rate', 'not set', 'No data', 'Failed']])

    # ---------------- Incident
    img('ISO42001-Incident', 'pass', 'Jira AI Incident Board - 2026 Incidents', 'png', A,
        'Jira Service Management', 'https://maritimeservices.atlassian.net/jira/software/projects/AII/boards/12', '#0052cc', ['Board', 'AI Incidents', 'Reports', 'Settings', 'Backlog'],
        'AI Incidents (AII) - resolved with lessons learned',
        (['Key', 'Summary', 'Severity', 'Time to resolve', 'Post-incident review', 'Status'], [110, 400, 100, 140, 190, 130]),
        [['AII-2026-001', 'ETA model drift after Suez rerouting', 'Sev2', '19 h', 'PIR-001 done', 'Completed'], ['AII-2026-002', 'PdM false alert storm on 3 vessels', 'Sev2', '7 h', 'PIR-002 done', 'Completed'],
         ['AII-2026-003', 'LLM answered outside knowledge base', 'Sev3', '2 d', 'PIR-003 done', 'Completed'], ['AII-2026-004', 'PII in LLM prompt log', 'Sev1', '4 h', 'PIR-004 done', 'Completed'],
         ['AII-2026-005', 'Rollback of eta-prediction v3.1', 'Sev3', '3 h', 'PIR-005 done', 'Completed']],
        banner='5 AI incidents YTD, 5 closed; 100% have post-incident review approved by Priya Nair (CISO).')
    doc('ISO42001-Incident', 'fail', 'AI Incident Response Procedure (draft)', 'docx', meta('AIMS-INC-00', CISO, '(not approved)', '0.2', '2025-02-24'), [
        S('Procedure', 'Staff should tell their manager if the AI gives a wrong answer. The manager will decide what to do.'),
        S('Gaps', 'Severity levels, reporting channel, regulatory notification and post-incident review not defined. No incident log exists for AI systems.'),
        S('Approval', 'Not signed.')], R)

    # ---------------- HumanOv
    img('ISO42001-HumanOv', 'pass', 'Approval Workflow - Human Review of AI Recommendations', 'png', A,
        'MarineOps Admin - AI Oversight', 'https://admin.marineops.maritimeservices.com/ai-oversight/queue', '#1f4e79', ['Dashboard', 'Review queue', 'Overrides', 'Settings', 'Audit log'],
        'AI recommendations requiring human review (confidence < 0.80 or safety-critical)',
        (['Recommendation', 'System', 'Confidence', 'Reviewer', 'Decision', 'Status'], [230, 170, 120, 200, 220, 130]),
        [['REC-88213 Engine bearing service', 'AI-002 PdM', '0.74', 'Chief Eng. J. Tay', 'Accepted 2026-11-18', 'Completed'], ['REC-88240 Defer dry-dock', 'AI-002 PdM', '0.68', 'Fleet Ops Lead', 'Overridden 2026-11-18', 'Completed'],
         ['REC-88301 ETA change > 6h', 'AI-001 ETA', '0.77', 'Voyage Planner', 'Accepted 2026-11-19', 'Completed']],
        banner='Override rate Nov 2026: 9.1% (41 of 450 reviewed). Operators can disable AI-002 per vessel (kill-switch).')
    doc('ISO42001-HumanOv', 'fail', 'Support Assistant Operating Notes', 'pdf', meta('AIMS-HO-00', CTO, '(not approved)', '0.1', '2025-05-07'), [
        S('Behaviour', 'The LLM support assistant replies to customer chats automatically and closes tickets it considers resolved.'),
        S('Oversight', 'No review step, escalation path or override defined. Agents can read transcripts afterwards if they have time.'),
        S('Status', 'Draft notes, unsigned.')], R)
    return M


if __name__ == '__main__':
    out = sys.argv[1]
    m = build(out)
    assert len(m) == 22 and all(os.path.exists(os.path.join(out, i['file'])) for i in m)
    json.dump(m, open(os.path.join(out, 'manifest.json'), 'w'), indent=1)
    print(len(m), 'items ->', out)
