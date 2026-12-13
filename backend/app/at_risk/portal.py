"""Read-only portal adapters. The agent never changes anything on the portal.

``FixturePortal`` serves 60 made-up students for development and acceptance
testing. ``SsaPortal`` is deliberately not implemented until the portal link,
screenshots of the student pages and the university's written permission to
automate login are available (see the open questions in the requirements).
"""
from datetime import date, timedelta
import json
from pathlib import Path

from ..settings import ROOT
from .config import Account, AtRiskConfigData, read_secret, secret_name

FIXTURE = ROOT / "data" / "at_risk_fixture" / "students.json"


class PortalError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class FixturePortal:
    """Made-up records only. Behaviour dates are stored as ``days_ago`` so the fixture never ages."""

    def __init__(self, config: AtRiskConfigData, today: date, path: Path = FIXTURE):
        self.config, self.today, self.path = config, today, path
        self.logged_in: str | None = None

    def login(self, reason: str, account: Account):
        if reason in self.config.portal.fixture_login_failures:
            raise PortalError("portal_login_failed")
        self.logged_in = reason

    def students(self):
        if not self.logged_in:
            raise PortalError("portal_not_logged_in")
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            rows = data["students"]
        except (OSError, ValueError, KeyError, TypeError):
            raise PortalError("portal_read_failed") from None
        if not isinstance(rows, list):
            raise PortalError("portal_read_failed")
        result = []
        for row in rows:
            row = dict(row) if isinstance(row, dict) else row
            if isinstance(row, dict) and isinstance(row.get("behaviour"), list):
                converted = []
                for item in row["behaviour"]:
                    if isinstance(item, dict) and "days_ago" in item:
                        item = {**{k: v for k, v in item.items() if k != "days_ago"},
                                "date": (self.today - timedelta(days=int(item["days_ago"]))).isoformat()}
                    converted.append(item)
                row["behaviour"] = converted
            result.append(row)
        return result

    def logout(self):
        self.logged_in = None


class SsaPortal:
    def __init__(self, config: AtRiskConfigData, today: date):
        self.config = config

    def login(self, reason: str, account: Account):
        if not self.config.portal.permission_confirmed:
            raise PortalError("portal_permission_not_confirmed")
        if not account.portal_username or not read_secret(secret_name(reason, "portal")):
            raise PortalError("portal_credentials_missing")
        # Needs the portal link and page screenshots before it can be built.
        raise PortalError("portal_not_configured")

    def students(self):
        raise PortalError("portal_not_configured")

    def logout(self):
        return None


def open_portal(config: AtRiskConfigData, today: date):
    return FixturePortal(config, today) if config.portal.kind == "fixture" else SsaPortal(config, today)
