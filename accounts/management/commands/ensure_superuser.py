import os

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = (
        "Create or promote a staff/superuser account. Safe to run on every "
        "deploy: existing passwords are never overwritten."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--username",
            default=os.environ.get("SUPERUSER_USERNAME", ""),
            help="Username to create or promote (or SUPERUSER_USERNAME).",
        )
        parser.add_argument(
            "--email",
            default=os.environ.get("SUPERUSER_EMAIL", ""),
            help="Email address for the account (or SUPERUSER_EMAIL).",
        )
        parser.add_argument(
            "--password",
            default=os.environ.get("SUPERUSER_PASSWORD", ""),
            help=(
                "Initial password for a newly created account (or "
                "SUPERUSER_PASSWORD). Never stored in the repository."
            ),
        )

    def handle(self, *args, **options):
        username = (options["username"] or "").strip()
        email = (options["email"] or "").strip()
        password = options["password"] or ""

        if not username:
            raise CommandError(
                "Provide --username or set SUPERUSER_USERNAME."
            )

        user = User.objects.filter(username__iexact=username).first()
        created = user is None

        if created:
            user = User(username=username, email=email, role="buyer")
        else:
            existing_email = (user.email or "").strip().lower()
            expected_email = email.strip().lower()
            if expected_email and existing_email and existing_email != expected_email:
                self.stderr.write(
                    self.style.WARNING(
                        f"Username '{username}' already exists with a different "
                        "email address; refusing to promote it."
                    )
                )
                return
            if expected_email:
                user.email = email

        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.is_verified = True

        # Only set the password for a new account or one that has no usable
        # password yet. This keeps a password chosen by the owner intact on
        # later deploys even if SUPERUSER_PASSWORD is still configured.
        if password and (created or not user.has_usable_password()):
            user.set_password(password)
        elif created:
            user.set_unusable_password()

        user.save()

        action = "Created" if created else "Promoted"
        self.stdout.write(
            self.style.SUCCESS(
                f"{action} superuser '{user.username}' <{user.email or 'no email'}>."
            )
        )
        if not user.has_usable_password():
            self.stdout.write(
                self.style.WARNING(
                    "No usable password is set. Set SUPERUSER_PASSWORD in the "
                    f"environment and redeploy, or run: "
                    f"python manage.py changepassword {user.username}"
                )
            )
