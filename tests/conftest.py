"""
Shared test fixtures for the compliance audit agent test suite.
"""

import os
import sys
import shutil
import tempfile
import pytest
import atexit

# Configure isolated stores BEFORE application imports during test collection.
_run_root = tempfile.mkdtemp(prefix="policyguard_tests_")
for _key, _relative in {
    "CHROMA_DIR": "chroma", "CHECKPOINT_DB": "checkpoints.db", "KG_FILE": "graph.json",
    "LOG_DIR": "logs", "REPORTS_DIR": "reports", "UPLOAD_DIR": "uploads",
    "POLICYGUARD_DATA_DIR": "policyguard",
}.items():
    os.environ[_key] = os.path.join(_run_root, _relative)
os.environ["LLM_PROVIDER"] = "ollama"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["ANONYMIZED_TELEMETRY"] = "False"
atexit.register(shutil.rmtree, _run_root, ignore_errors=True)

# Ensure the project root is on the Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(scope="session")
def test_data_dir():
    """Create a temporary directory for test data that persists across the session."""
    tmp = tempfile.mkdtemp(prefix="compliance_test_")
    yield tmp
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture
def sample_regulations():
    """Return a minimal sample of regulations for testing."""
    return {
        "GDPR": {
            "Article 5": {
                "title": "Principles relating to processing of personal data",
                "summary": "Personal data shall be processed lawfully, fairly and transparently.",
            },
            "Article 17": {
                "title": "Right to erasure ('right to be forgotten')",
                "summary": "The data subject has the right to obtain erasure of personal data.",
            },
        },
        "SOC 2": {
            "CC6 - Logical and Physical Access Controls": {
                "title": "Logical and Physical Access Controls",
                "summary": "Access to information and systems is restricted and monitored.",
            },
        },
    }


@pytest.fixture
def sample_audit_data():
    """Return sample audit data for PDF report testing."""
    return {
        "title": "GDPR Compliance Audit Report",
        "framework": "GDPR",
        "date": "2026-07-13",
        "executive_summary": (
            "This audit evaluates the organization's compliance with GDPR requirements. "
            "Overall risk level is Medium with several areas requiring attention."
        ),
        "findings": [
            {
                "title": "Data Breach Notification",
                "description": "Current process notifies within 96 hours instead of required 72 hours.",
                "risk_level": "High",
                "recommendation": "Implement automated breach detection and notification system.",
            },
            {
                "title": "Consent Management",
                "description": "Cookie consent mechanism meets current requirements.",
                "risk_level": "Low",
                "recommendation": "Continue monitoring for regulatory updates.",
            },
            {
                "title": "Data Encryption",
                "description": "Some databases store PII without encryption at rest.",
                "risk_level": "Critical",
                "recommendation": "Enable AES-256 encryption for all databases containing PII.",
            },
        ],
        "overall_risk": "Medium",
        "confidence_score": 0.85,
    }


@pytest.fixture
def sample_query():
    """Return a sample compliance query."""
    return "What are the GDPR requirements for data breach notification?"


@pytest.fixture
def sample_document_text():
    """Return sample policy document text for ingestion testing."""
    return (
        "Company Data Protection Policy\n\n"
        "1. Data Collection: We collect personal data only with explicit consent.\n"
        "2. Data Storage: All personal data is encrypted at rest using AES-256.\n"
        "3. Data Retention: Personal data is retained for no longer than 5 years.\n"
        "4. Breach Notification: In the event of a data breach, we will notify the "
        "supervisory authority within 72 hours of becoming aware of the breach.\n"
        "5. Data Subject Rights: Individuals have the right to access, rectify, and "
        "erase their personal data upon request.\n"
    )
