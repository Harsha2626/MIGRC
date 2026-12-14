"""ISO/IEC 42001:2023 Annex A evidence (A.2 .. A.10) for the Maritime Services org.

Usage: python scripts/gen_iso42001_evidence_p2.py <out_dir>  -> files + manifest.json (2 per control)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_iso_evidence import pdf, dcx, xlsx, csvf, meta, shot  # noqa: E402

CISO, CEO = 'Priya Nair (CISO)', 'Daniel Tan (CEO)'
CTO, ITM, HR = 'Marcus Lee (CTO)', 'Aisha Rahman (IT Manager)', 'Grace Lim (HR Lead)'
NAV = ['Dashboard', 'Models', 'Data', 'Reports', 'Settings']
DESC = {
    'ISO42001-A2': ('AI Policies', 'Policies that guide AI use and development, aligned with business objectives and other organizational policies, reviewed at planned intervals.'),
    'ISO42001-A3': ('Internal Organization (Roles and Responsibilities)', 'Defined and allocated AI roles and responsibilities, and a process to report concerns about AI systems.'),
    'ISO42001-A4': ('Resources for AI Systems', 'Documented resources for AI systems: data, tooling, system and computing resources, and human resources.'),
    'ISO42001-A5': ('Assessing Impacts of AI Systems', 'Process to assess and document the impacts of AI systems on individuals, groups and society across the lifecycle.'),
    'ISO42001-A6': ('AI System Lifecycle', 'Responsible design, development, verification, validation, deployment, operation and monitoring of AI systems.'),
    'ISO42001-A7': ('Data for AI Systems', 'Data management, acquisition, quality, provenance and preparation for AI systems.'),
    'ISO42001-A8': ('Information for Interested Parties', 'System documentation, user information, incident communication and reporting of AI systems to interested parties.'),
    'ISO42001-A9': ('Use of AI Systems', 'Processes and objectives for responsible use of AI systems, intended use and human oversight.'),
    'ISO42001-A10': ('Third-Party and Customer Relationships', 'Allocation of responsibilities with suppliers and customers, supplier due diligence for AI components.'),
}


def S(h, *lines):
    return (h, list(lines))


def build(out):
    os.makedirs(out, exist_ok=True)
    M = []

    def add(code, tag, title, ext, writer, expect, src='Manual Upload'):
        fname = f"{code.replace('.', '_')}_{tag}.{ext}"
        writer(os.path.join(out, fname))
        M.append(dict(code=code, title=title, desc=DESC[code][1], file=fname, source=src, expect=expect, extra=[]))

    def doc(code, tag, title, ext, head, secs, expect):
        w = pdf if ext == 'pdf' else dcx
        add(code, tag, title, ext, lambda p: w(p, title, head, secs), expect)

    def tab(code, tag, title, ext, header, rows, expect):
        w = xlsx if ext == 'xlsx' else csvf
        add(code, tag, title, ext, lambda p: w(p, header, rows), expect)

    def img(code, tag, title, expect, *a, **k):
        add(code, tag, title, 'png', lambda p: shot(p, *a, **k), expect, src='Integration')

    A, R = 'Approved', 'Rejected'

    # ---------------- A2
    c = 'ISO42001-A2'
    doc(c, 'pass', 'Artificial Intelligence Policy v1.2 with Acknowledgement Record', 'pdf', meta('POL-AI-01', CISO, CEO, '1.2', '2026-02-09'), [
        S('Purpose and scope', 'Applies to all AI systems developed, operated or procured for MarineOps: the ETA prediction model (ML-ETA), the predictive-maintenance model (ML-PDM) and the LLM support assistant (LLM-SUP), in production on AWS ap-southeast-1.'),
        S('Policy statements', 'AI systems shall be fair, transparent, safe and subject to human oversight; each system has a named owner; high-impact systems require an AI impact assessment before release (PRO-AIA-01); no customer personal data is used to train models without documented lawful basis; third-party model use follows POL-SUP-01.'),
        S('Alignment', 'Aligned with business objective OBJ-2026-07 (AI features with zero Sev-1 AI incidents) and with POL-ISP-01 v3.1, the Privacy Policy and the Singapore Model AI Governance Framework (2nd ed.).'),
        S('Communication and review', 'Published 2026-02-12; acknowledged by 62 of 62 employees and 5 of 5 contractors (MIGRC report 2026-02-28). Reviewed annually and on material change; this version follows the review of 2026-02-04. Next review due 2027-02-09.'),
        S('Approval', 'Prepared by Priya Nair (CISO); approved and signed by Daniel Tan (CEO), 2026-02-09.')], A)
    doc(c, 'fail', 'AI Usage Guidelines', 'docx', meta('POL-AI-00', CTO, '', '0.2', '2024-08-19'), [
        S('Statement', 'Employees may use AI tools to be more productive. Be careful with confidential information and use good judgement.'),
        S('Scope', 'Not defined. No list of AI systems in scope. No reference to company objectives or other policies.'),
        S('Review', 'Last reviewed 2024-08-19. No review schedule. Not approved by management; approval signature: ______________')], R)

    # ---------------- A3
    c = 'ISO42001-A3'
    tab(c, 'pass', 'AIMS Roles, Responsibilities and Authorities Matrix 2026', 'xlsx',
        ['AI role', 'Holder', 'Responsibilities', 'Authority', 'Appointed', 'Competence evidence', 'Concern reporting channel'],
        [['AI governance lead', CISO, 'Maintain AIMS, report to top management quarterly', 'Block release of non-conforming AI systems', '2026-01-20', 'ISO 42001 Lead Implementer cert AI-LI-5521', 'ai-governance@maritime-services'],
         ['AI system owner ML-ETA', CTO, 'Performance, drift, change approval', 'Approve model promotion', '2026-01-20', 'Secure SDLC cert 2026-03-19', 'Jira project AIC'],
         ['AI system owner LLM-SUP', ITM, 'Support assistant usage, guardrail review', 'Disable assistant in an incident', '2026-01-20', 'AWS ML Specialty MLS-4410', 'Jira project AIC'],
         ['Data steward', 'Tom Wong (DevOps Engineer)', 'Dataset registry, lineage, quality gates', 'Quarantine datasets', '2026-01-22', 'AWS Data Analytics DA-2278', 'Jira project AIC'],
         ['AI ethics reviewer', HR, 'Fairness and workforce-impact review', 'Escalate to CEO', '2026-01-22', 'PDPA practitioner PDPA-1180', 'ai-governance@maritime-services'],
         ['Executive sponsor', CEO, 'Resources and policy approval', 'Final approval', '2026-01-08', 'n/a', 'Management Review']], A)
    doc(c, 'fail', 'Engineering Team Organisation Chart', 'pdf', meta('HR-ORG-11', HR, CEO, '1.0', '2025-03-10'), [
        S('Teams', 'Platform (8 engineers), Data (6), Mobile (4), QA (3). Reporting lines to the CTO.'),
        S('AI responsibilities', 'Not stated. No owner is named for any model in production. No channel is defined for raising concerns about AI behaviour.'),
        S('Status', 'Chart dated 2025-03-10; does not reflect hires since March 2025.')], R)

    # ---------------- A4
    c = 'ISO42001-A4'
    img(c, 'pass', 'Amazon SageMaker Model Registry - Production Model Groups', A,
        'Amazon SageMaker', 'https://ap-southeast-1.console.aws.amazon.com/sagemaker/home#/model-registry', '#232f3e', NAV,
        'Model Registry (ap-southeast-1) - account 4412 production',
        (['Model group', 'Version', 'Status', 'Approved by', 'Instance', 'Training data'], [250, 110, 160, 190, 150, 190]),
        [['ml-eta-predictor', 'v14', 'Approved', 'marcus.lee', 'ml.m5.xlarge', 'ds-voyages-2026q1'],
         ['ml-pdm-engine', 'v7', 'Approved', 'marcus.lee', 'ml.g4dn.xlarge', 'ds-engine-telemetry-q2'],
         ['llm-support-guardrail', 'v3', 'Approved', 'aisha.rahman', 'ml.m5.large', 'ds-support-kb-2026'],
         ['ml-eta-predictor', 'v15', 'Pending', 'n/a', 'ml.m5.xlarge', 'ds-voyages-2026q3']],
        banner='GPU budget FY2026-B-021: SGD 54,000 allocated; 61% consumed at 2026-11-20. Encryption with KMS key alias/ml-prod enabled.')
    doc(c, 'fail', 'AI Compute and Tooling Inventory (draft)', 'docx', meta('AI-RES-00', '[Owner name]', '[Approver]', '[version]', '[date]'), [
        S('Data resources', '[List datasets used for AI systems]'),
        S('Tooling', '[List frameworks, MLOps tooling, registries]'),
        S('Computing resources', 'Notebook instance ml.t3.medium in the development account (sandbox). Production capacity: [to be completed]'),
        S('Human resources', '[Roles and FTE]'), S('Budget', '[SGD]')], R)

    # ---------------- A5
    c = 'ISO42001-A5'
    doc(c, 'pass', 'AI System Impact Assessment AIA-2026-003 - ETA Prediction Model (ML-ETA v14)', 'pdf', meta('AIA-2026-003', CTO, CISO, '1.0', '2026-04-23'), [
        S('System and context', 'ML-ETA predicts vessel arrival times for 14 customer vessels and 9 port agents. Intended use: operational planning; not used for safety-of-navigation decisions. Assessment per PRO-AIA-01 using ISO/IEC 42005 headings.'),
        S('Affected parties and impacts', 'Port agents and charterers (scheduling and demurrage cost exposure), vessel crews (indirect, berth timing), end customers. Identified impacts: I-1 financial harm from ETA error > 6h (likelihood 2, severity 3); I-2 unequal accuracy across trade lanes; I-3 over-reliance by planners.'),
        S('Evidence', 'Holdout MAE 1.8h across 41,200 voyages; MAE by lane: Intra-Asia 1.5h, Asia-Europe 2.3h, Trans-Pacific 2.6h (disparity within the 1.5x tolerance). Confidence interval shown in UI; planners trained 2026-03-30 (18 of 18).'),
        S('Mitigations and residual impact', 'Display of 80% prediction interval, manual override, monthly lane-level accuracy review. Residual impact rated Low (score 4). Reassessment triggers: model major version, new trade lane, MAE drift > 20%.'),
        S('Approval', 'Assessed by Marcus Lee (CTO) with Grace Lim (ethics reviewer) 2026-04-14; approved by Priya Nair (CISO) 2026-04-23; accepted by Daniel Tan (CEO) 2026-04-24.')], A)
    doc(c, 'fail', 'AI Impact Assessment - LLM Support Assistant', 'docx', meta('AIA-2025-001', CTO, '', '0.5', '2025-06-02'), [
        S('Summary', 'The assistant answers customer support questions. Impact is expected to be minimal.'),
        S('Affected parties', 'Customers.'),
        S('Evidence', 'None attached. No evaluation results, no consideration of incorrect answers, data exposure or vulnerable users.'),
        S('Status', 'Draft written before production launch (2025-06-02). System has since changed model provider and scope; assessment not updated and not approved.')], R)

    # ---------------- A6
    c = 'ISO42001-A6'
    doc(c, 'pass', 'AI System Lifecycle Procedure and Release Record - ML-PDM v7', 'pdf', meta('SOP-AIL-02', CTO, CISO, '1.3', '2026-06-30'), [
        S('Lifecycle gates', 'G1 requirements and impact assessment; G2 data readiness; G3 verification (unit, integration, reproducible training); G4 validation against acceptance criteria; G5 deployment approval; G6 monitoring and retirement.'),
        S('Release record ML-PDM v7', 'Acceptance criteria: recall >= 0.85 and false-alarm rate <= 8% on holdout. Results: recall 0.89, false-alarm rate 6.1% on 12,480 engine-hours windows across 9 vessels. Reproducibility: training run mlflow-run-7f3a91 re-executed with identical metrics (diff 0.002).'),
        S('Deployment and monitoring', 'Canary 10% for 7 days (2026-06-16..06-23) with no alert regressions; full rollout 2026-06-24. Drift monitors: PSI threshold 0.2, alert to PagerDuty; rollback to v6 documented and exercised 2026-06-10.'),
        S('Sign-off', 'G4 approved by Marcus Lee (CTO) 2026-06-12; G5 approved by Priya Nair (CISO) 2026-06-23. Procedure approved by Daniel Tan (CEO) 2026-06-30.')], A)
    img(c, 'fail', 'CI Pipeline marineops-ml-train - Validation Gates (dev branch)', R,
        'GitHub Actions', 'https://github.com/maritime-services/marineops-ml/actions/runs/9921', '#24292f', NAV,
        'marineops-ml / train-and-release - branch feature/eta-v15-dev',
        (['Stage', 'Gate', 'Status', 'Duration', 'Environment'], [300, 330, 190, 150, 190]),
        [['Build', 'Container build', 'Passed', '3m 12s', 'dev'],
         ['Data validation', 'Schema and drift checks', 'Disabled', '-', 'dev'],
         ['Model validation', 'Accuracy vs acceptance criteria', 'Disabled', '-', 'dev'],
         ['Bias check', 'Lane-level disparity', 'Disabled', '-', 'dev'],
         ['Deploy', 'Push to production endpoint', 'Failed', '0m 41s', 'dev']])

    # ---------------- A7
    c = 'ISO42001-A7'
    img(c, 'pass', 'AWS Glue Data Catalog - Training Dataset Lineage and Quality', A,
        'AWS Glue Data Catalog', 'https://ap-southeast-1.console.aws.amazon.com/glue/home#/catalog/datasets', '#1b3a5c', NAV,
        'Dataset registry - production AI datasets (owner: data steward Tom Wong)',
        (['Dataset', 'Source / provenance', 'Rows', 'Quality score', 'PII', 'Retention'], [240, 330, 120, 140, 130, 150]),
        [['ds-voyages-2026q1', 'MarineOps voyage DB + AIS feed SUP-003', '1,284,300', '99.2%', 'None', '36 months'],
         ['ds-engine-telemetry-q2', 'Vessel IoT gateway (customer consented)', '8,912,040', '98.7%', 'None', '24 months'],
         ['ds-support-kb-2026', 'Published help articles (412 docs)', '412', '100%', 'None', '12 months'],
         ['ds-eval-holdout-v3', 'Stratified holdout, hash-split 2026-03-02', '41,200', '99.5%', 'None', '36 months']],
        banner='Lineage verified 2026-11-18: 4 of 4 datasets traced to source system and licence. Schema drift checks: Passed.')
    tab(c, 'fail', 'Training Data Source List', 'csv', ['Dataset', 'Source', 'Rows', 'Quality check', 'Licence / consent', 'Owner'],
        [['voyages_export.csv', 'Unknown - copied from shared drive', '~1.2M', 'Not performed', '', ''],
         ['engine_data_old.csv', 'Exported by former contractor', 'unknown', 'Not performed', 'Not recorded', ''],
         ['support_tickets_all.csv', 'Helpdesk export incl. customer names and emails', '38,000', 'Not performed', 'No basis recorded', ''],
         ['ais_scrape.json', 'Web scrape of public tracker', 'unknown', 'Not performed', 'Terms not reviewed', '']], R)

    # ---------------- A8
    c = 'ISO42001-A8'
    img(c, 'pass', 'MarineOps Model Card - ETA Prediction (ML-ETA v14)', A,
        'MarineOps Trust Portal', 'https://trust.maritime-services.example/ai/model-cards/ml-eta-v14', '#0b5cab', NAV,
        'Model card ML-ETA v14 - published 2026-04-28 (reviewed by Priya Nair)',
        (['Section', 'Content', 'Audience', 'Status'], [230, 560, 200, 170]),
        [['Intended use', 'Voyage planning for port agents; not for navigation safety', 'Customers', 'Active'],
         ['Performance', 'MAE 1.8h on 41,200 voyages; Trans-Pacific 2.6h', 'Customers', 'Active'],
         ['Limitations', 'Reduced accuracy during port congestion and typhoon rerouting', 'Customers', 'Active'],
         ['Human oversight', 'Planner override; 80% prediction interval shown', 'Customers', 'Active'],
         ['Incident reporting', 'ai-incidents@maritime-services, response 24h', 'All', 'Active']],
        banner='Customer notification of v14 release sent 2026-04-28 to 14 of 14 customers.')
    doc(c, 'fail', 'LLM Support Assistant User Notice (2024 draft)', 'docx', meta('AI-INFO-00', 'Support Lead', '', '0.1', '2024-10-07'), [
        S('Notice', 'Our virtual assistant can help with your questions.'),
        S('Missing', 'No disclosure that responses are AI generated, no limitations, no description of data handling, no contact for reporting errors or incidents.'),
        S('Status', 'Not published. Pending legal review since 2024-10-07.')], R)

    # ---------------- A9
    c = 'ISO42001-A9'
    tab(c, 'pass', 'Responsible Use Objectives and Human Oversight Monitoring - Jan-Oct 2026', 'xlsx',
        ['AI system', 'Intended use', 'Objective', 'Measure', 'Target', 'Oct 2026 actual', 'Oversight control', 'Reviewed by / date'],
        [['LLM-SUP', 'Draft answers for support agents', 'Accuracy', 'Agent-accepted answers', '>= 80%', '86.4% (3,120 answers)', 'Agent review before send', 'Aisha Rahman 2026-11-04'],
         ['LLM-SUP', 'Draft answers for support agents', 'Safety', 'Guardrail blocks reviewed', '100% in 48h', '100% (47 of 47)', 'Weekly red-team review', 'Priya Nair 2026-11-04'],
         ['ML-ETA', 'Voyage planning', 'Accuracy', 'Holdout MAE', '<= 2.0h', '1.8h', 'Planner override', 'Marcus Lee 2026-11-03'],
         ['ML-PDM', 'Maintenance prioritisation', 'Reliability', 'Recall', '>= 0.85', '0.88', 'Engineer confirms alert', 'Marcus Lee 2026-11-03'],
         ['All', 'Misuse reports', 'Zero unresolved', 'Open AI concerns > 30 days', '0', '0', 'Concern channel', 'Priya Nair 2026-11-04']], A)
    doc(c, 'fail', 'Generative AI Acceptable Use Rules - Pilot', 'pdf', meta('AUP-AI-00', ITM, CISO, '0.8', '2025-01-14'), [
        S('Pilot rules', 'Pilot group of 5 engineers may use public chatbots for drafting code and text.'),
        S('Intended use', 'Not defined for production systems. No objectives or measures. No human oversight requirement for customer-facing output.'),
        S('Status', 'Pilot ended 2025-04-30; rules never extended to the 62-person workforce or to the production support assistant. Not signed by the approver.')], R)

    # ---------------- A10
    c = 'ISO42001-A10'
    doc(c, 'pass', 'Model Provider Due Diligence Report - LLM API Supplier SUP-007', 'pdf', meta('SUP-DD-007', CISO, CEO, '1.0', '2026-03-17'), [
        S('Scope', 'Due diligence on the foundation-model provider used by LLM-SUP via API (contract MSA-2026-007, signed 2026-03-10). Conducted 2026-02-16..03-13 under POL-SUP-01 v1.6.'),
        S('Findings', 'SOC 2 Type II report (period to 2025-12-31) and ISO 27001 certificate reviewed; zero-retention and no-training-on-customer-data clause confirmed in DPA (clause 6.3); data processed in Singapore region; sub-processor list received (5 entries); breach notification within 48h.'),
        S('Responsibility allocation', 'Provider: model safety, availability 99.9%. Maritime Services: prompt design, guardrails, output review, customer communication. Customer responsibilities documented in the MarineOps AI addendum v1.1 sent to 14 of 14 customers.'),
        S('Decision', 'Approved with conditions: annual review (due 2027-03), quarterly evaluation of model updates. Approved by Priya Nair (CISO) and Daniel Tan (CEO), 2026-03-17.')], A)
    img(c, 'fail', 'Vendor Risk Register - AI Suppliers', R,
        'Vendor Risk Manager', 'https://vendor-risk.maritime-services.example/register?category=ai', '#5b2a86', NAV,
        'AI supplier register',
        (['Supplier', 'Service', 'Last assessed', 'Contract', 'DPA', 'Status'], [250, 330, 160, 160, 130, 180]),
        [['Foundation-model API provider', 'LLM-SUP inference', 'Never', 'Open', 'Open', 'Open'],
         ['AIS data feed (SUP-003)', 'ETA training data', '2024-05-12', 'Open', 'No', 'Open'],
         ['Labelling contractor', 'Fault-event labels', 'Never', 'Open', 'Open', 'Open'],
         ['Weather API', 'ETA features', '2024-09-30', 'Yes', 'No', 'Open']])
    return M


if __name__ == '__main__':
    out = sys.argv[1]
    m = build(out)
    json.dump(m, open(os.path.join(out, 'manifest.json'), 'w'), indent=1)
    print(len(m), 'items ->', out)
