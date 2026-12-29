"""Send account emails through Brevo's web API.

Render's free web services block the usual email (SMTP) ports, so this uses HTTPS. BREVO_API_KEY and
MAIL_FROM are read on the server. Without them, password reset says it is not set up.
"""
import json
import logging
import os
import urllib.request

log = logging.getLogger("udyog.mail")
ENDPOINT = "https://api.brevo.com/v3/smtp/email"


def _setting(name):
    return os.environ.get(name, "").strip()


def enabled():
    return bool(_setting("BREVO_API_KEY") and _setting("MAIL_FROM"))


def send(to, subject, text):
    """Return True if Brevo accepted the message. Never logs the address, the text or the key."""
    body = {"sender": {"name": "Udyog Mitra", "email": _setting("MAIL_FROM")}, "to": [{"email": to}],
            "subject": subject, "textContent": text}
    request = urllib.request.Request(ENDPOINT, json.dumps(body).encode(), {
        "Content-Type": "application/json", "Accept": "application/json", "api-key": _setting("BREVO_API_KEY")})
    try:
        with urllib.request.urlopen(request, timeout=20):
            return True
    except OSError as exc:  # HTTP errors, refused connections and timeouts
        log.warning("Email was not sent: %s %s", type(exc).__name__, getattr(exc, "code", ""))
        return False


def send_reset_code(to, code, minutes):
    return send(to, "Your Udyog Mitra password reset code",
                f"Your password reset code is {code}\n\nIt works for {minutes} minutes. Enter it on the page where you "
                "asked for it.\n\nIf you did not ask for this, ignore this email. Your password has not changed.")
