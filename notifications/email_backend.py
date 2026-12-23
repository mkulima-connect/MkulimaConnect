"""Email backend that relays messages through a Google Apps Script webhook.

Render's free tier blocks outbound SMTP (ports 25/465/587), so the app hands
messages to a small Apps Script web app over HTTPS instead. The script runs as
the Gmail account owner and calls ``GmailApp.sendEmail``.
"""

from email.utils import parseaddr

import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends.base import BaseEmailBackend


class WebhookEmailBackend(BaseEmailBackend):
    """POST messages to an Apps Script web app; see DEPLOY.md for the script."""

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        url = getattr(settings, "EMAIL_WEBHOOK_URL", "")
        if not url:
            raise ImproperlyConfigured("EMAIL_WEBHOOK_URL is not configured.")

        token = getattr(settings, "EMAIL_WEBHOOK_TOKEN", "")
        timeout = getattr(settings, "EMAIL_WEBHOOK_TIMEOUT", 30)
        from_name = getattr(settings, "EMAIL_WEBHOOK_FROM_NAME", "Mavuno Digital")

        sent = 0
        for message in email_messages:
            payload = {
                "token": token,
                "subject": message.subject,
                "body": message.body,
                "from_name": from_name,
                "to": list(message.to),
                "bcc": list(message.bcc),
                "cc": list(message.cc),
                "reply_to": list(getattr(message, "reply_to", []) or []),
            }
            try:
                response = requests.post(url, json=payload, timeout=timeout)
                response.raise_for_status()
                data = response.json()
            except (requests.RequestException, ValueError):
                if self.fail_silently:
                    continue
                raise

            if not isinstance(data, dict) or not data.get("ok"):
                error = data.get("error") if isinstance(data, dict) else None
                if self.fail_silently:
                    continue
                raise RuntimeError(error or "The email webhook rejected the message.")
            sent += 1

        return sent


class BrevoApiEmailBackend(BaseEmailBackend):
    """Send mail through Brevo's HTTPS API instead of SMTP.

    Brevo SMTP can reject Render's outbound IP with ``525 5.7.1 Unauthorized
    IP address`` when an IP allowlist is enabled on the Brevo account or SMTP
    key. The HTTPS API avoids SMTP port/IP restrictions entirely.
    """

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        api_key = getattr(settings, "BREVO_API_KEY", "")
        if not api_key:
            raise ImproperlyConfigured("BREVO_API_KEY is not configured.")

        url = getattr(settings, "BREVO_API_URL", "https://api.brevo.com/v3/smtp/email")
        timeout = getattr(settings, "BREVO_API_TIMEOUT", 30)
        from_name = getattr(settings, "EMAIL_WEBHOOK_FROM_NAME", "Mavuno Digital")

        sent = 0
        for message in email_messages:
            sender_name, sender_email = parseaddr(str(message.from_email or settings.DEFAULT_FROM_EMAIL))
            sender = {
                "name": sender_name or from_name,
                "email": sender_email,
            }
            recipients = []
            raw_recipients = []
            for address in list(message.to) + list(message.cc) + list(message.bcc):
                if not address:
                    continue
                if address not in raw_recipients:
                    raw_recipients.append(address)
                _, addr = parseaddr(str(address))
                if addr and addr != sender_email and addr not in recipients:
                    recipients.append(addr)
            if not recipients:
                recipients = [parseaddr(str(address))[1] or address for address in raw_recipients]
            recipients = [addr for addr in recipients if addr]
            if not recipients:
                continue

            html_body = next(
                (
                    content
                    for mimetype, content in getattr(message, "alternatives", [])
                    if mimetype == "text/html"
                ),
                None,
            )
            reply_to = list(getattr(message, "reply_to", []) or [])

            try:
                # Send one HTTPS request per recipient so no address is exposed
                # to another recipient and Brevo's per-request recipient cap
                # cannot be hit by broadcasts.
                for address in recipients:
                    payload = {
                        "sender": sender,
                        "to": [{"email": address}],
                        "subject": message.subject,
                        "textContent": message.body or "",
                    }
                    if html_body:
                        payload["htmlContent"] = html_body
                    if reply_to:
                        _, reply_email = parseaddr(str(reply_to[0]))
                        if reply_email:
                            payload["replyTo"] = {"email": reply_email}
                    response = requests.post(
                        url,
                        json=payload,
                        headers={
                            "api-key": api_key,
                            "content-type": "application/json",
                            "accept": "application/json",
                        },
                        timeout=timeout,
                    )
                    response.raise_for_status()
            except requests.HTTPError as exc:
                if self.fail_silently:
                    continue
                response = exc.response
                detail = ""
                if response is not None:
                    try:
                        data = response.json()
                        detail = str(data.get("message") or data)
                    except ValueError:
                        detail = response.text
                status = response.status_code if response is not None else "?"
                raise RuntimeError(
                    f"Brevo API error ({status}): {detail[:300]}"
                ) from exc
            except requests.RequestException:
                if self.fail_silently:
                    continue
                raise
            sent += 1

        return sent
