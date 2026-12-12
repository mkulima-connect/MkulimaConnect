from unittest.mock import Mock, patch

from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMessage
from django.test import SimpleTestCase, override_settings

from notifications.email_backend import WebhookEmailBackend


def _response(payload):
    response = Mock()
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    return response


@override_settings(
    EMAIL_WEBHOOK_URL="https://script.example.com/exec",
    EMAIL_WEBHOOK_TOKEN="secret-token",
)
class WebhookEmailBackendTests(SimpleTestCase):
    def _message(self):
        return EmailMessage(
            subject="New platform link",
            body="Our platform has moved.",
            from_email="sender@example.com",
            to=["sender@example.com"],
            bcc=["farmer@example.com", "buyer@example.com"],
        )

    def test_posts_payload_and_counts_message(self):
        with patch(
            "notifications.email_backend.requests.post",
            return_value=_response({"ok": True, "sent": 3}),
        ) as post:
            sent = WebhookEmailBackend().send_messages([self._message()])

        self.assertEqual(sent, 1)
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["token"], "secret-token")
        self.assertEqual(payload["subject"], "New platform link")
        self.assertEqual(payload["to"], ["sender@example.com"])
        self.assertEqual(payload["bcc"], ["farmer@example.com", "buyer@example.com"])

    def test_rejected_message_raises(self):
        with patch(
            "notifications.email_backend.requests.post",
            return_value=_response({"ok": False, "error": "unauthorized"}),
        ):
            with self.assertRaises(RuntimeError):
                WebhookEmailBackend().send_messages([self._message()])

    def test_fail_silently_skips_errors(self):
        with patch(
            "notifications.email_backend.requests.post",
            return_value=_response({"ok": False, "error": "unauthorized"}),
        ):
            sent = WebhookEmailBackend(fail_silently=True).send_messages(
                [self._message()]
            )
        self.assertEqual(sent, 0)

    @override_settings(EMAIL_WEBHOOK_URL="")
    def test_missing_url_raises(self):
        with self.assertRaises(ImproperlyConfigured):
            WebhookEmailBackend().send_messages([self._message()])
