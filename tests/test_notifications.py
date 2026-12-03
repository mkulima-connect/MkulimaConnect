import shutil
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from notifications.models import Notification
from tests import ModelTestMixin


class NotificationTests(ModelTestMixin, TestCase):
    @classmethod
    def setUpClass(cls):
        cls._media_dir = tempfile.mkdtemp()
        cls._override = override_settings(MEDIA_ROOT=cls._media_dir)
        cls._override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(cls._media_dir, ignore_errors=True)

    def _image(self, name="note.png"):
        buf = BytesIO()
        Image.new("RGB", (20, 20), (30, 80, 40)).save(buf, "PNG")
        buf.seek(0)
        return SimpleUploadedFile(name, buf.read(), content_type="image/png")

    def test_notifications_require_login(self):
        res = self.client.get(reverse("notifications:list"))
        self.assertEqual(res.status_code, 302)
        self.assertIn("/accounts/login/", res.url)

    def test_farmer_sees_all_and_farmer_notifications(self):
        Notification.objects.create(title="All", message="A", audience=Notification.AUDIENCE_ALL)
        Notification.objects.create(title="Farmers", message="F", audience=Notification.AUDIENCE_FARMERS)
        Notification.objects.create(title="Buyers", message="B", audience=Notification.AUDIENCE_BUYERS)

        farmer = self.create_user("farmer1", role="farmer")
        self.client.force_login(farmer)
        res = self.client.get(reverse("notifications:list"))
        self.assertContains(res, "All")
        self.assertContains(res, "Farmers")
        self.assertNotContains(res, "Buyers")

    def test_buyer_sees_all_and_buyer_notifications(self):
        Notification.objects.create(title="All", message="A", audience=Notification.AUDIENCE_ALL)
        Notification.objects.create(title="Farmers", message="F", audience=Notification.AUDIENCE_FARMERS)
        Notification.objects.create(title="Buyers", message="B", audience=Notification.AUDIENCE_BUYERS)

        buyer = self.create_user("buyer1", role="buyer")
        self.client.force_login(buyer)
        res = self.client.get(reverse("notifications:list"))
        self.assertContains(res, "All")
        self.assertContains(res, "Buyers")
        self.assertNotContains(res, "Farmers")

    def test_admin_can_post_notification_with_image(self):
        admin = self.create_user("admin1", role="buyer")
        admin.is_staff = True
        admin.is_superuser = True
        admin.save()
        self.client.force_login(admin)

        res = self.client.post(
            reverse("notifications:list"),
            {
                "title": "Harvest update",
                "message": "Fresh maize available",
                "audience": Notification.AUDIENCE_ALL,
                "image": self._image(),
            },
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        n = Notification.objects.get(title="Harvest update")
        self.assertTrue(n.image)

    def test_non_admin_cannot_post_notification(self):
        buyer = self.create_user("buyer2", role="buyer")
        self.client.force_login(buyer)
        res = self.client.post(
            reverse("notifications:list"),
            {"title": "Nope", "message": "Should fail", "audience": Notification.AUDIENCE_ALL},
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Notification.objects.filter(title="Nope").exists())

    def test_direct_notification_only_visible_to_recipient(self):
        farmer = self.create_user("farmer_direct", role="farmer")
        buyer = self.create_user("buyer_direct", role="buyer")
        Notification.objects.create(title="Private update", message="Only you", recipient=farmer)

        self.client.force_login(farmer)
        res = self.client.get(reverse("notifications:list"))
        self.assertContains(res, "Private update")

        self.client.force_login(buyer)
        res = self.client.get(reverse("notifications:list"))
        self.assertNotContains(res, "Private update")

    def test_viewing_notifications_marks_direct_as_read(self):
        farmer = self.create_user("farmer_read", role="farmer")
        note = Notification.objects.create(title="Order update", message="Paid", recipient=farmer)
        self.assertIsNone(note.read_at)

        self.client.force_login(farmer)
        self.client.get(reverse("notifications:list"))

        note.refresh_from_db()
        self.assertIsNotNone(note.read_at)

    def test_unread_direct_notifications_count_in_navigation(self):
        farmer = self.create_user("farmer_badge", role="farmer")
        Notification.objects.create(title="Unread update", message="New", recipient=farmer)
        self.client.force_login(farmer)

        res = self.client.get(reverse("dashboards:farmer"))
        self.assertContains(res, 'nav-badge">1<')
