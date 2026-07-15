"""Unit tests for HITL marker detection/cleanup and regulation lookups.

Ported from the root-level scratch script test_agent.py (the assertion-bearing
parts; the print-based import smoke checks were dropped).
"""

from agent import detect_hitl_flags, clean_hitl_markers
from regulations import get_frameworks, get_sections, lookup


class TestDetectHitlFlags:
    def test_detects_hitl_flag_marker(self):
        flags = detect_hitl_flags("[HITL_FLAG] This clause may require legal interpretation.")
        assert len(flags) > 0

    def test_no_false_positive_on_clear_text(self):
        flags = detect_hitl_flags("GDPR Article 33 requires breach notification within 72 hours.")
        assert flags == []

    def test_detects_multiple_uncertainty_phrases(self):
        flags = detect_hitl_flags(
            "This interpretation may vary by jurisdiction.\n"
            "You should consult a compliance professional for this specific case."
        )
        assert len(flags) >= 2

    def test_empty_input_returns_empty(self):
        assert detect_hitl_flags("") == []


class TestCleanHitlMarkers:
    def test_removes_marker(self):
        cleaned = clean_hitl_markers("[HITL_FLAG] This clause needs review.")
        assert "[HITL_FLAG]" not in cleaned
        assert "This clause needs review." in cleaned

    def test_passthrough_without_markers(self):
        assert clean_hitl_markers("Normal text without markers.") == "Normal text without markers."


class TestRegulationLookups:
    def test_every_framework_has_sections(self):
        for fw in get_frameworks():
            assert len(get_sections(fw)) > 0

    def test_known_lookups_resolve(self):
        cases = [
            ("GDPR", "Article 17"),
            ("SOC 2", "CC6 - Logical and Physical Access Controls"),
            ("HIPAA", "Security Rule"),
            ("PCI-DSS", "Requirement 8"),
            ("ISO 27001", "A.9 - Access Control"),
        ]
        for framework, section in cases:
            result = lookup(framework, section)
            assert result is not None, f"Lookup failed for {framework} / {section}"
            assert "title" in result
