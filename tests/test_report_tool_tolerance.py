"""generate_audit_report must survive the argument names small models actually use.

Observed live: llama3.2:3b called the tool with check_compliance's argument
names (policy_description / compliance_status / risk_severity) and omitted the
then-required title / scope / findings. The call raised a validation error and
the error text was rendered to the user as the finished audit report.
"""

from tools import generate_audit_report


def _run(**kwargs) -> str:
    return generate_audit_report.invoke(kwargs)


class TestAliasArguments:
    def test_observed_bad_kwargs_still_produce_a_report(self):
        out = _run(
            policy_description="8-char passwords without MFA",
            risk_severity="",
            remediation_steps="",
            compliance_status="Non-Compliant",
            framework="PCI-DSS",
        )
        assert "COMPLIANCE AUDIT REPORT" in out
        assert "Error invoking tool" not in out
        assert "8-char passwords without MFA" in out
        assert "Non-Compliant" in out
        assert "PCI-DSS" in out

    def test_policy_description_fills_scope(self):
        out = _run(policy_description="MD5 hashing", framework="PCI-DSS")
        assert "MD5 hashing" in out

    def test_remediation_steps_appended(self):
        out = _run(
            policy_description="MD5 hashing",
            framework="PCI-DSS",
            remediation_steps="Switch to bcrypt.",
        )
        assert "Switch to bcrypt." in out


class TestCorrectArguments:
    def test_proper_call_is_unaffected(self):
        out = _run(
            title="Q1 PCI-DSS Audit",
            scope="Password storage",
            findings="- MD5 is insecure.",
            framework="PCI-DSS",
        )
        assert "Q1 PCI-DSS Audit" in out
        assert "Password storage" in out
        assert "- MD5 is insecure." in out


class TestNoFabrication:
    def test_findings_summarise_only_what_was_supplied(self):
        # scope is present, so it is echoed — nothing beyond it is invented.
        out = _run(title="T", scope="Password storage", framework="GDPR")
        assert "Password storage" in out
        assert "No findings were supplied" not in out

    def test_nothing_supplied_is_declared_not_invented(self):
        out = _run(title="T", framework="GDPR")
        assert "No findings were supplied" in out

    def test_missing_scope_is_declared_not_invented(self):
        out = _run(title="T", findings="- something", framework="GDPR")
        assert "Scope not specified" in out
