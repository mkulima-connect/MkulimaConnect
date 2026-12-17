from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from common.upload_validation import validate_image_upload, validate_video_upload


class Notification(models.Model):
    AUDIENCE_ALL = "all"
    AUDIENCE_FARMERS = "farmers"
    AUDIENCE_BUYERS = "buyers"
    AUDIENCE_CHOICES = [
        (AUDIENCE_ALL, _("All users")),
        (AUDIENCE_FARMERS, _("Farmers")),
        (AUDIENCE_BUYERS, _("Buyers")),
    ]

    title = models.CharField(_("title"), max_length=200)
    message = models.TextField(_("message"))
    link = models.CharField(
        _("link"),
        max_length=500,
        blank=True,
        default="",
        help_text=_("Optional internal URL, for example /chat/1/."),
    )
    image = models.ImageField(
        _("image"),
        upload_to="notifications/images/",
        blank=True,
        null=True,
        validators=[validate_image_upload],
    )
    video = models.FileField(
        _("video"),
        upload_to="notifications/videos/",
        blank=True,
        null=True,
        validators=[validate_video_upload],
    )
    audience = models.CharField(_("audience"), max_length=20, choices=AUDIENCE_CHOICES, default=AUDIENCE_ALL)
    region = models.CharField(
        _("region"),
        max_length=100,
        blank=True,
        default="",
        help_text=_("Leave blank to reach every region. Otherwise matches the region on user profiles."),
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
        verbose_name=_("recipient"),
        help_text=_("Leave blank for a broadcast announcement."),
    )
    read_at = models.DateTimeField(_("read at"), null=True, blank=True)
    emailed_at = models.DateTimeField(_("emailed at"), null=True, blank=True)
    emailed_count = models.PositiveIntegerField(_("emailed count"), default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_notifications",
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("notification")
        verbose_name_plural = _("notifications")

    def __str__(self):
        return self.title

    @property
    def is_direct(self):
        return self.recipient_id is not None

    @property
    def is_read(self):
        return self.read_at is not None

    @property
    def is_video(self):
        if not self.video:
            return False
        name = (self.video.name or "").lower()
        return name.endswith((".mp4", ".webm", ".ogg", ".mov", ".m4v"))
