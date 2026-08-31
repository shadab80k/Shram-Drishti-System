"""Synthetic Demo Knowledge Base - seed content.

IMPORTANT (AGENTS.md rule "no hallucinated legal content"):
Every source and requirement here is SYNTHETIC ILLUSTRATIVE CONTENT, created
for this prototype's evaluation. It is explicitly labelled as such in
`disclaimer` and `citation`. Nothing here claims to be real statute text;
the production system would ingest real labour codes through the KB
approval workflow (see docs/GOVT_ADOPTION_ROADMAP.md).
"""

from typing import Any

SOURCES: list[dict[str, Any]] = [
    {
        "code": "SRC-DEMO-WR",
        "title": "Wage Records (Synthetic Demo Requirements)",
        "citation": "Synthetic Demo KB v1.0, Chapter W (illustrative)",
        "requirements": [
            {
                "requirement_code": "REQ-WR-01",
                "title": "Wage register maintained for every wage period",
                "description": (
                    "Every establishment must produce a wage register covering each wage "
                    "period, listing every employed person with days paid, gross wage, "
                    "deductions and net wage."
                ),
                "applies_to_doc_types": ["wage_register"],
                "expected_fields": ["EMP_ID", "DAYS_PAID", "GROSS", "DEDUCTIONS", "NET"],
                "evidence_expectation": "Wage register page rows for the period under review.",
                "severity_hint": "high",
                "rules": [
                    {
                        "rule_code": "RULE-WR-01",
                        "rule_type": "presence",
                        "description": "Deductions and net wage must be recorded for every wage row.",
                        "config": {"fields": ["DEDUCTIONS", "NET"], "doc_type": "wage_register"},
                        "severity": "medium",
                    },
                    {
                        "rule_code": "RULE-WR-02",
                        "rule_type": "roster_completeness",
                        "description": "Every employee in the attendance register must appear in the wage register.",
                        "config": {"reference_doc": "attendance_register", "doc_type": "wage_register"},
                        "severity": "high",
                    },
                ],
            },
            {
                "requirement_code": "REQ-WR-02",
                "title": "Net wage equals gross wage minus deductions",
                "description": "For each wage entry, the recorded net wage should equal gross wage minus recorded deductions.",
                "applies_to_doc_types": ["wage_register"],
                "expected_fields": ["GROSS", "DEDUCTIONS", "NET"],
                "evidence_expectation": "Wage register row showing gross, deductions and net.",
                "severity_hint": "high",
                "rules": [
                    {
                        "rule_code": "RULE-WR-03",
                        "rule_type": "numeric_relation",
                        "description": "NET == GROSS - DEDUCTIONS within tolerance of 1 rupee.",
                        "config": {"expr": "net == gross - deductions", "tolerance": 1.0},
                        "severity": "high",
                    }
                ],
            },
        ],
    },
    {
        "code": "SRC-DEMO-ATT",
        "title": "Attendance Records (Synthetic Demo Requirements)",
        "citation": "Synthetic Demo KB v1.0, Chapter A (illustrative)",
        "requirements": [
            {
                "requirement_code": "REQ-ATT-01",
                "title": "Attendance register produced for every month",
                "description": "A monthly attendance register recording days present per employee must be produced for each month of the review period.",
                "applies_to_doc_types": ["attendance_register"],
                "expected_fields": ["EMP_ID", "MONTH", "DAYS_PRESENT"],
                "evidence_expectation": "Attendance register pages for each month.",
                "severity_hint": "high",
                "rules": [
                    {
                        "rule_code": "RULE-ATT-01",
                        "rule_type": "document_presence",
                        "description": "Attendance register must be on record (missing document check).",
                        "config": {"doc_type": "attendance_register", "min_docs": 3},
                        "severity": "high",
                    }
                ],
            },
            {
                "requirement_code": "REQ-ATT-02",
                "title": "Days paid must not exceed days present",
                "description": "Days paid in the wage register must not exceed days present in the attendance register for the same employee and period.",
                "applies_to_doc_types": ["wage_register", "attendance_register"],
                "expected_fields": ["DAYS_PAID", "DAYS_PRESENT"],
                "evidence_expectation": "Matching wage row and attendance row for the employee.",
                "severity_hint": "critical",
                "rules": [
                    {
                        "rule_code": "RULE-CROSS-01",
                        "rule_type": "cross_doc_compare",
                        "description": "days_paid <= days_present per employee per period.",
                        "config": {"metric_a": "days_paid", "metric_b": "days_present", "op": "lte"},
                        "severity": "critical",
                    }
                ],
            },
        ],
    },
    {
        "code": "SRC-DEMO-EPF",
        "title": "Provident Fund Records (Synthetic Demo Requirements)",
        "citation": "Synthetic Demo KB v1.0, Chapter E (illustrative)",
        "requirements": [
            {
                "requirement_code": "REQ-EPF-01",
                "title": "EPF statement covers all employees",
                "description": "The EPF contribution statement must list every employee appearing in the wage register.",
                "applies_to_doc_types": ["epf_statement", "wage_register"],
                "expected_fields": ["EMP_ID", "WAGE_BASE", "EPF_CONTRIB"],
                "evidence_expectation": "EPF statement rows vs wage register roster.",
                "severity_hint": "high",
                "rules": [
                    {
                        "rule_code": "RULE-EPF-01",
                        "rule_type": "roster_completeness",
                        "description": "Every wage-register employee must appear in the EPF statement.",
                        "config": {"reference_doc": "wage_register", "doc_type": "epf_statement"},
                        "severity": "high",
                    }
                ],
            },
            {
                "requirement_code": "REQ-EPF-02",
                "title": "EPF wage base consistent with wages paid",
                "description": "The EPF wage base for an employee must not fall below half of the gross wage paid in the period (illustrative synthetic threshold).",
                "applies_to_doc_types": ["epf_statement", "wage_register"],
                "expected_fields": ["WAGE_BASE", "GROSS"],
                "evidence_expectation": "EPF wage base vs wage register gross.",
                "severity_hint": "high",
                "rules": [
                    {
                        "rule_code": "RULE-EPF-02",
                        "rule_type": "cross_doc_ratio",
                        "description": "epf_wage_base >= 0.5 * gross wage.",
                        "config": {"numerator": "epf_wage_base", "denominator": "gross", "min_ratio": 0.5},
                        "severity": "high",
                    }
                ],
            },
        ],
    },
    {
        "code": "SRC-DEMO-LIC",
        "title": "Establishment Licence (Synthetic Demo Requirements)",
        "citation": "Synthetic Demo KB v1.0, Chapter L (illustrative)",
        "requirements": [
            {
                "requirement_code": "REQ-LIC-01",
                "title": "Licence must be valid on the review date",
                "description": "The establishment's registration/licence must be valid (not expired) on the date of the compliance review.",
                "applies_to_doc_types": ["licence"],
                "expected_fields": ["VALID UPTO"],
                "evidence_expectation": "Licence certificate showing validity date.",
                "severity_hint": "high",
                "rules": [
                    {
                        "rule_code": "RULE-LIC-01",
                        "rule_type": "date_validity",
                        "description": "Licence validity date must be in the future relative to the review date.",
                        "config": {"field": "VALID UPTO", "review_date": "2025-04-01"},
                        "severity": "high",
                    }
                ],
            },
            {
                "requirement_code": "REQ-LIC-02",
                "title": "No duplicate wage entries",
                "description": "The wage register must not contain duplicate entries for the same employee in a wage period (record integrity).",
                "applies_to_doc_types": ["wage_register"],
                "expected_fields": ["EMP_ID"],
                "evidence_expectation": "Wage register rows for the period.",
                "severity_hint": "medium",
                "rules": [
                    {
                        "rule_code": "RULE-LIC-02",
                        "rule_type": "uniqueness",
                        "description": "No duplicate EMP_ID rows within a wage register page.",
                        "config": {"key": "EMP_ID"},
                        "severity": "medium",
                    }
                ],
            },
        ],
    },
]

KB_DISCLAIMER = (
    "Synthetic Demo KB v1.0 - illustrative content for prototype evaluation only. "
    "Not legal advice, not government statute text."
)
