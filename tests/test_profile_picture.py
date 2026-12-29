import shutil
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image

from tests import ModelTestMixin


class ProfilePictureTests(ModelTestMixin):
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

    def setUp(self):
        super().setUp()
        self.user = self.create_user("avataruser", role="buyer")
        self.client.force_login(self.user)

    def _image_upload(self):
        buffer = BytesIO()
        Image.new("RGB", (32, 32), (57, 91, 55)).save(buffer, "PNG")
        buffer.seek(0)
        return SimpleUploadedFile("avatar.png", buffer.read(), content_type="image/png")

    def test_uploaded_profile_picture_is_shown(self):
        response = self.client.post(
            reverse("accounts:profile_update"),
            {"username": self.user.username, "profile_picture": self._image_upload()},
        )
        self.assertEqual(response.status_code, 302)

        self.user.refresh_from_db()
        self.assertTrue(self.user.profile_picture)

        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, self.user.profile_picture.url)
        self.assertContains(response, "profile-avatar")

    def test_profile_placeholder_when_no_picture(self):
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, "profile-avatar-fallback")

    def test_profile_picture_visible_to_other_users_on_supplier_profile(self):
        self.user.role = "farmer"
        self.user.save(update_fields=["role"])
        self.user.profile_picture = self._image_upload()
        self.user.save()

        other = self.create_user("viewer", role="buyer")
        self.client.force_login(other)
        response = self.client.get(reverse("products:supplier_detail", args=[self.user.id]))
        self.assertContains(response, self.user.profile_picture.url)
        self.assertContains(response, "supplier-avatar")
