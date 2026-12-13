"""At-Risk Students agent: a separate PolicyGuard section.

Fixed rules decide who is at risk, for which reason and at which level. The local
model only writes the email text. Nothing is sent without approval while review
mode is on. See docs/AT_RISK_STUDENTS.md.
"""
REASONS = ("behaviour", "attendance", "cgpa")
LEVELS = ("high", "medium", "low")
