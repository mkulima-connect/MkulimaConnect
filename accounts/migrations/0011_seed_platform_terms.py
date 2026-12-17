from django.db import migrations
from django.utils import timezone


def seed_terms(apps, schema_editor):
    PlatformTerms = apps.get_model('accounts', 'PlatformTerms')
    if PlatformTerms.objects.exists():
        return
    body = "\n".join([
        "TERMS AND CONDITIONS GOVERNING USERS OF MAVUNO DIGITAL PLATFORM",
        "",
        "The following terms and conditions apply exclusively to the Mavuno Digital and all users are deemed to have read, understood and accepted.",
        "",
        "Use of Personal Data",
        "",
        "Owner of the Platform shall have the right to store the personal information entered onto the Mavuno Digital by farmers and buyers purely for direct private contact marketing or research purposes, all the while respecting and retaining the privacy of the farmers and buyers unless required to be disclosed by competent authority strictly under the confines of the relevant empowering law.",
        "",
        "General Terms and Conditions of the Mavuno Digital",
        "",
        "1. Farmers only allowed to post picture related to agrobusiness products.",
        "2. Any picture that violate Tanzania social media laws and regulations are strictly not allowed in this platform.",
        "3. Legal actions will be taken to any user of platform that violate rules and condition of this platform.",
        "4. At Mavuno Digital we value your privacy and are committed to protecting and processing your personal information responsibly.",
    ])
    now = timezone.now()
    PlatformTerms.objects.create(body=body, is_active=True, effective_at=now, created_at=now, updated_at=now)


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0010_terms_acceptance'),
    ]

    operations = [
        migrations.RunPython(seed_terms, migrations.RunPython.noop),
    ]
