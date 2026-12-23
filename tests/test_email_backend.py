from unittest.mock import Mock, patch

import requests
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMessage
from django.test import SimpleTestCase, override_settings

from notifications.email_backend import BrevoApiEmailBackend, WebhookEmailBackend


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


class BrevoApiEmailBackendTests(SimpleTestCase):
    def _message(self):
        return EmailMessage(
            subject="New platform link",
            body="Our platform has moved.",
            from_email="Mavuno Digital <ntapalahabibu@gmail.com>",
            to=["Mavuno Digital <ntapalahabibu@gmail.com>"],
            bcc=["farmer@example.com", "buyer@example.com"],
        )

    @override_settings(
        BREVO_API_KEY="xkeysib-test-key",
        DEFAULT_FROM_EMAIL="Mavuno Digital <ntapalahabibu@gmail.com>",
    )
    def test_posts_one_request_per_bcc_recipient(self):
        with patch(
            "notifications.email_backend.requests.post",
            return_value=_response({"messageId": "abc"}),
        ) as post:
            sent = BrevoApiEmailBackend().send_messages([self._message()])

        self.assertEqual(sent, 1)
        self.assertEqual(post.call_count, 2)
        headers = post.call_args.kwargs["headers"]
        self.assertEqual(headers["api-key"], "xkeysib-test-key")
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["sender"], {
            "name": "Mavuno Digital",
            "email": "ntapalahabibu@gmail.com",
        })
        self.assertEqual(payload["to"], [{"email": "buyer@example.com"}])
        self.assertEqual(payload["subject"], "New platform link")
        self.assertEqual(payload["textContent"], "Our platform has moved.")

    @override_settings(BREVO_API_KEY="")
    def test_missing_api_key_raises(self):
        with self.assertRaises(ImproperlyConfigured):
            BrevoApiEmailBackend().send_messages([self._message()])

    @override_settings(BREVO_API_KEY="xkeysib-test-key")
    def test_http_error_can_be_silenced(self):
        with patch(
            "notifications.email_backend.requests.post",
            side_effect=requests.RequestException("401"),
        ):
            sent = BrevoApiEmailBackend(fail_silently=True).send_messages([self._message()])
        self.assertEqual(sent, 0)

    @override_settings(BREVO_API_KEY="xkeysib-test-key")
    def test_http_error_includes_brevo_message(self):
        response = Mock()
        response.status_code = 401
        response.json.return_value = {"code": "unauthorized", "message": "Key not authorized"}
        error = requests.HTTPError("401 Client Error", response=response)
        with patch("notifications.email_backend.requests.post", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "Brevo API error \\(401\\): Key not authorized"):
                BrevoApiEmailBackend().send_messages([self._message()])
