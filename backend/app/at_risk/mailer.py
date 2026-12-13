"""Send email from the account that matches each reason.

``outbox`` mode (default) writes standard .eml files under the local runtime
folder so the whole flow can be tested with made-up students and no real mail.
``smtp`` mode logs in with that reason's account; its password is read from an
environment variable and never stored in the database or repository.
"""
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
import re
import smtplib
import ssl
import time

from .config import AtRiskConfigData, read_secret, secret_name


class MailError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def build(account, to, subject, body, reference, original_to=""):
    message = EmailMessage()
    domain = account.sender_email.split("@")[-1] if account.sender_email else "localhost"
    message["From"] = formataddr((account.sender_name, account.sender_email))
    message["To"] = to
    message["Subject"] = subject
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain=domain)
    message["X-PolicyGuard-Reference"] = reference
    if original_to:
        message["X-PolicyGuard-Test-Redirect"] = "original recipient " + original_to
    message.set_content(body)
    return message


class Mailer:
    def __init__(self, settings, config: AtRiskConfigData):
        self.settings, self.config = settings, config

    def send(self, reason: str, to: str, subject: str, body: str, reference: str, *, allow_redirect=True) -> dict:
        account = self.config.accounts[reason]
        if not account.sender_email:
            raise MailError("sender_address_missing")
        if not to:
            raise MailError("recipient_missing")
        original = ""
        if allow_redirect and self.config.delivery.test_recipient:
            original, to = to, self.config.delivery.test_recipient
        message = build(account, to, subject, body, reference, original)
        record = {"mode": self.config.delivery.mode, "account": account.label, "from": account.sender_email,
                  "to": to, "message_id": message["Message-ID"], "at": time.time()}
        if original:
            record["redirected_from"] = original
        if self.config.delivery.mode == "outbox":
            folder = self.settings.data_dir / "at_risk_outbox" / reason
            folder.mkdir(parents=True, exist_ok=True)
            safe = re.sub(r"[^A-Za-z0-9_.-]", "_", reference)[:80]
            path = folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{safe}.eml"
            path.write_bytes(bytes(message))
            record["outbox_file"] = path.relative_to(self.settings.data_dir).as_posix()
            return record
        if self.settings.offline:
            raise MailError("offline_mode_blocks_smtp")
        password = read_secret(secret_name(reason, "smtp"))
        if not account.smtp_host or not account.smtp_username:
            raise MailError("smtp_account_incomplete")
        if not password:
            raise MailError("smtp_password_missing")
        try:
            context = ssl.create_default_context()
            if account.smtp_port == 465:
                client = smtplib.SMTP_SSL(account.smtp_host, account.smtp_port, timeout=30, context=context)
            else:
                client = smtplib.SMTP(account.smtp_host, account.smtp_port, timeout=30)
            with client:
                if account.smtp_port != 465 and account.smtp_starttls:
                    client.starttls(context=context)
                client.login(account.smtp_username, password)
                refused = client.send_message(message)
            if refused:
                raise MailError("recipient_refused")
        except smtplib.SMTPAuthenticationError:
            raise MailError("smtp_login_failed") from None
        except smtplib.SMTPRecipientsRefused:
            raise MailError("recipient_refused") from None
        except (smtplib.SMTPException, OSError):
            raise MailError("smtp_unavailable") from None
        return record
