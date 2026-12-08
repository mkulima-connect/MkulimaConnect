import os

from django.core.management.base import BaseCommand, CommandError

from accounts.superuser import SuperuserConflict, ensure_superuser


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

        if not username:
            raise CommandError(
                "Provide --username or set SUPERUSER_USERNAME."
            )

        try:
            user, created = ensure_superuser(
                username,
                options["email"] or "",
                options["password"] or "",
            )
        except SuperuserConflict as exc:
            self.stderr.write(self.style.WARNING(str(exc)))
            return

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
                    "environment and redeploy, or run: "
                    f"python manage.py changepassword {user.username}"
                )
            )
