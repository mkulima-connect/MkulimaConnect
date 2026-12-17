from django import forms
from django.utils.translation import gettext_lazy as _

from common.upload_validation import validate_image_upload, validate_video_upload

from .models import Notification


class NotificationForm(forms.ModelForm):
    class Meta:
        model = Notification
        fields = ["title", "message", "image", "video", "audience", "region", "link"]
        labels = {
            "title": _("Title"),
            "message": _("Message"),
            "image": _("Image"),
            "video": _("Video"),
            "audience": _("Audience"),
            "region": _("Region"),
            "link": _("Link"),
        }
        widgets = {
            "message": forms.Textarea(attrs={"rows": 4}),
            "region": forms.TextInput(attrs={"placeholder": _("All regions")}),
        }

    def clean_image(self):
        return validate_image_upload(self.cleaned_data.get("image"))

    def clean_video(self):
        return validate_video_upload(self.cleaned_data.get("video"))

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("message") and not cleaned.get("image") and not cleaned.get("video"):
            raise forms.ValidationError(_("Please provide a message, image, or video."))
        return cleaned
