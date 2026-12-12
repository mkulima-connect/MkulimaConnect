import shutil
import tempfile
from io import BytesIO

from django.core import mail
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

    def _regional_user(self, username, role, region):
        user = self.create_user(username, role=role)
        user.region = region
        user.save(update_fields=["region"])
        return user

    def test_region_targeted_broadcast_only_visible_in_region(self):
        Notification.objects.create(
            title="Dodoma meetup",
            message="Regional update",
            audience=Notification.AUDIENCE_ALL,
            region="Dodoma",
        )

        dodoma = self._regional_user("dodoma_viewer", "farmer", "Dodoma")
        self.client.force_login(dodoma)
        res = self.client.get(reverse("notifications:list"))
        self.assertContains(res, "Dodoma meetup")

        mbeya = self._regional_user("mbeya_viewer", "farmer", "Mbeya")
        self.client.force_login(mbeya)
        res = self.client.get(reverse("notifications:list"))
        self.assertNotContains(res, "Dodoma meetup")

    def test_regional_broadcast_still_respects_audience(self):
        farmer = self._regional_user("dodoma_farmer", "farmer", "Dodoma")
        self._regional_user("dodoma_buyer", "buyer", "Dodoma")
        Notification.objects.create(
            title="Farmer input subsidy",
            message="Apply now",
            audience=Notification.AUDIENCE_FARMERS,
            region="Dodoma",
        )

        self.client.force_login(farmer)
        res = self.client.get(reverse("notifications:list"))
        self.assertContains(res, "Farmer input subsidy")

        buyer = self._regional_user("dodoma_buyer2", "buyer", "Dodoma")
        self.client.force_login(buyer)
        res = self.client.get(reverse("notifications:list"))
        self.assertNotContains(res, "Farmer input subsidy")

    def test_region_match_is_case_insensitive(self):
        farmer = self._regional_user("case_farmer", "farmer", "Dodoma")
        Notification.objects.create(
            title="Case update",
            message="Regional update",
            audience=Notification.AUDIENCE_ALL,
            region="dodoma",
        )
        self.client.force_login(farmer)
        res = self.client.get(reverse("notifications:list"))
        self.assertContains(res, "Case update")

    def test_user_without_region_does_not_see_regional_broadcast(self):
        farmer = self.create_user("no_region_farmer", role="farmer")
        Notification.objects.create(
            title="Regional only",
            message="Regional update",
            audience=Notification.AUDIENCE_ALL,
            region="Dodoma",
        )
        self.client.force_login(farmer)
        res = self.client.get(reverse("notifications:list"))
        self.assertNotContains(res, "Regional only")

    def test_blank_region_broadcast_reaches_regional_user(self):
        farmer = self._regional_user("any_farmer", "farmer", "Mbeya")
        Notification.objects.create(
            title="National update",
            message="For everyone",
            audience=Notification.AUDIENCE_ALL,
        )
        self.client.force_login(farmer)
        res = self.client.get(reverse("notifications:list"))
        self.assertContains(res, "National update")

    def test_admin_can_post_regional_notification(self):
        admin = self.create_user("admin_region", role="buyer")
        admin.is_staff = True
        admin.is_superuser = True
        admin.save()
        self.client.force_login(admin)

        res = self.client.post(
            reverse("notifications:list"),
            {
                "title": "Arusha exhibition",
                "message": "Meet suppliers",
                "audience": Notification.AUDIENCE_ALL,
                "region": "Arusha",
            },
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        note = Notification.objects.get(title="Arusha exhibition")
        self.assertEqual(note.region, "Arusha")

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

    def _admin(self, username):
        admin = self.create_user(username, role="buyer")
        admin.is_staff = True
        admin.is_superuser = True
        admin.save()
        return admin

    def test_seeded_independence_day_broadcast_reaches_farmers_and_buyers(self):
        note = Notification.objects.get(
            title="Happy Independence Day", recipient__isnull=True
        )
        self.assertEqual(note.audience, Notification.AUDIENCE_ALL)
        self.assertEqual(note.region, "")
        self.assertTrue(note.image.name.endswith("independence-day-2026.jpeg"))

        farmer = self.create_user("seeded_farmer", role="farmer")
        buyer = self.create_user("seeded_buyer", role="buyer")
        for user in (farmer, buyer):
            self.client.force_login(user)
            res = self.client.get(reverse("notifications:list"))
            self.assertContains(res, "Happy Independence Day")

    def test_admin_can_remove_notification(self):
        admin = self._admin("admin_delete")
        note = Notification.objects.create(title="Remove me", message="Bye")
        self.client.force_login(admin)

        res = self.client.post(
            reverse("notifications:delete", args=[note.pk]), follow=True
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Notification.objects.filter(pk=note.pk).exists())

    def test_non_admin_cannot_remove_notification(self):
        buyer = self.create_user("buyer_delete", role="buyer")
        note = Notification.objects.create(title="Keep me", message="Stay")
        self.client.force_login(buyer)

        res = self.client.post(
            reverse("notifications:delete", args=[note.pk]), follow=True
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(Notification.objects.filter(pk=note.pk).exists())

    def test_removing_notification_requires_post(self):
        admin = self._admin("admin_delete_get")
        note = Notification.objects.create(title="Get me", message="Stay")
        self.client.force_login(admin)

        res = self.client.get(reverse("notifications:delete", args=[note.pk]))
        self.assertEqual(res.status_code, 405)
        self.assertTrue(Notification.objects.filter(pk=note.pk).exists())

    def test_removing_notification_requires_login(self):
        note = Notification.objects.create(title="Anon note", message="Stay")
        res = self.client.post(reverse("notifications:delete", args=[note.pk]))
        self.assertEqual(res.status_code, 302)
        self.assertIn("/accounts/login/", res.url)
        self.assertTrue(Notification.objects.filter(pk=note.pk).exists())

    def test_superuser_can_email_broadcast(self):
        admin = self._admin("admin_email")
        note = Notification.objects.create(
            title="New platform link",
            message="Our platform has moved.",
            link="https://mavunodigital-ucyl.onrender.com/",
            audience=Notification.AUDIENCE_ALL,
        )
        farmer = self.create_user("email_farmer", role="farmer")
        buyer = self.create_user("email_buyer", role="buyer")
        self.client.force_login(admin)

        res = self.client.post(
            reverse("notifications:email", args=[note.pk]), follow=True
        )

        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.subject, "New platform link")
        self.assertIn("https://mavunodigital-ucyl.onrender.com/", sent.body)
        self.assertCountEqual(sent.bcc, [farmer.email, buyer.email])
        note.refresh_from_db()
        self.assertIsNotNone(note.emailed_at)
        self.assertEqual(note.emailed_count, 2)

    def test_email_respects_audience_and_region(self):
        admin = self._admin("admin_email_region")
        note = Notification.objects.create(
            title="Dodoma farmers",
            message="Regional update",
            audience=Notification.AUDIENCE_FARMERS,
            region="Dodoma",
        )
        farmer = self._regional_user("dodoma_email_farmer", "farmer", "Dodoma")
        self._regional_user("mbeya_email_farmer", "farmer", "Mbeya")
        self._regional_user("dodoma_email_buyer", "buyer", "Dodoma")
        self.client.force_login(admin)

        self.client.post(reverse("notifications:email", args=[note.pk]), follow=True)

        self.assertEqual(len(mail.outbox), 1)
        self.assertCountEqual(mail.outbox[0].bcc, [farmer.email])

    def test_staff_without_superuser_cannot_email(self):
        staff = self.create_user("staff_email", role="buyer")
        staff.is_staff = True
        staff.save()
        note = Notification.objects.create(title="Staff test", message="Hi")
        self.create_user("recipient_email", role="buyer")
        self.client.force_login(staff)

        self.client.post(reverse("notifications:email", args=[note.pk]), follow=True)

        self.assertEqual(len(mail.outbox), 0)
        note.refresh_from_db()
        self.assertIsNone(note.emailed_at)

    def test_notification_is_not_emailed_twice(self):
        admin = self._admin("admin_email_twice")
        note = Notification.objects.create(title="Once", message="Only once")
        self.create_user("recipient_twice", role="buyer")
        self.client.force_login(admin)

        self.client.post(reverse("notifications:email", args=[note.pk]), follow=True)
        self.client.post(reverse("notifications:email", args=[note.pk]), follow=True)

        self.assertEqual(len(mail.outbox), 1)
        note.refresh_from_db()
        self.assertEqual(note.emailed_count, 1)

    def test_superuser_sees_email_button(self):
        admin = self._admin("admin_email_ui")
        note = Notification.objects.create(title="Email UI", message="Hi")
        self.client.force_login(admin)
        res = self.client.get(reverse("notifications:list"))
        self.assertContains(res, reverse("notifications:email", args=[note.pk]))

    def test_admin_sees_remove_button_only_for_admins(self):
        admin = self._admin("admin_delete_ui")
        note = Notification.objects.create(title="UI note", message="Hi")
        self.client.force_login(admin)
        res = self.client.get(reverse("notifications:list"))
        self.assertContains(res, reverse("notifications:delete", args=[note.pk]))

        buyer = self.create_user("buyer_delete_ui", role="buyer")
        self.client.force_login(buyer)
        res = self.client.get(reverse("notifications:list"))
        self.assertNotContains(res, reverse("notifications:delete", args=[note.pk]))
