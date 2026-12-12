"""Email backend that relays messages through a Google Apps Script webhook.

Render's free tier blocks outbound SMTP (ports 25/465/587), so the app hands
messages to a small Apps Script web app over HTTPS instead. The script runs as
the Gmail account owner and calls ``GmailApp.sendEmail``.
"""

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
