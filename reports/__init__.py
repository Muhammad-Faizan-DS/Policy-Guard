"""
Reports module for the Compliance Audit Agent.

Provides professional PDF audit report generation from structured
audit data dictionaries.
"""

from reports.pdf_generator import AuditReportPDF, generate_audit_pdf

__all__ = [
    "AuditReportPDF",
    "generate_audit_pdf",
]
