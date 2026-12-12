from django.db import migrations

OLD_BRAND = "MkulimaConnect"
NEW_BRAND = "Mavuno Digital"


def _rewrite_brand(apps, source, target):
    Notification = apps.get_model("notifications", "Notification")
    for notification in Notification.objects.filter(message__contains=source).iterator():
        notification.message = notification.message.replace(source, target)
        notification.save(update_fields=["message"])
    for notification in Notification.objects.filter(title__contains=source).iterator():
        notification.title = notification.title.replace(source, target)
        notification.save(update_fields=["title"])


def rebrand_notifications(apps, schema_editor):
    _rewrite_brand(apps, OLD_BRAND, NEW_BRAND)


def restore_notifications(apps, schema_editor):
    _rewrite_brand(apps, NEW_BRAND, OLD_BRAND)


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0005_publish_independence_day_broadcast"),
    ]

    operations = [
        migrations.RunPython(rebrand_notifications, restore_notifications),
    ]
