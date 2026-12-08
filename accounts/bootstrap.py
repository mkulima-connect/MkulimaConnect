import os
import sys


def bootstrap_superuser(**kwargs):
    """Ensure the configured superuser after migrations.

    Driven entirely by environment variables so credentials never live in the
    repository. It runs on every ``migrate`` (including the one in the Render
    build command), which makes promotion work even when the dashboard shell is
    unavailable on free instances.
    """
    username = os.environ.get("SUPERUSER_USERNAME", "").strip()
    if not username:
        return

    from .superuser import SuperuserConflict, ensure_superuser

    email = os.environ.get("SUPERUSER_EMAIL", "").strip()
    password = os.environ.get("SUPERUSER_PASSWORD", "")

    try:
        user, created = ensure_superuser(username, email, password)
    except SuperuserConflict as exc:
        sys.stderr.write(f"Superuser bootstrap skipped: {exc}\n")
        return

    action = "Created" if created else "Promoted"
    sys.stdout.write(
        f"{action} superuser '{user.username}' <{user.email or 'no email'}>.\n"
    )
    if not user.has_usable_password():
        sys.stdout.write(
            "No usable password is set. Set SUPERUSER_PASSWORD in the "
            "environment and redeploy.\n"
        )
