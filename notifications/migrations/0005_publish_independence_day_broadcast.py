from django.db import migrations

TITLE = "Happy Independence Day"
MESSAGE = "MkulimaConnect wishes all farmers and buyers a happy Independence Day."
IMAGE = "notifications/images/independence-day-2026.jpeg"


def publish_broadcast(apps, schema_editor):
    """Publish the Independence Day greeting to every farmer and buyer."""
    Notification = apps.get_model("notifications", "Notification")
    Notification.objects.get_or_create(
        title=TITLE,
        image=IMAGE,
        recipient=None,
        defaults={
            "message": MESSAGE,
            "audience": "all",
            "region": "",
        },
    )


def remove_broadcast(apps, schema_editor):
    Notification = apps.get_model("notifications", "Notification")
    Notification.objects.filter(title=TITLE, image=IMAGE, recipient=None).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0004_notification_region"),
    ]

    operations = [
        migrations.RunPython(publish_broadcast, remove_broadcast),
    ]
