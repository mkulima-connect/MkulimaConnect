from django.contrib.auth import get_user_model
from django.db import transaction


class SuperuserConflict(Exception):
    """Raised when the requested username belongs to another email address."""


@transaction.atomic
def ensure_superuser(username, email="", password=""):
    """Create or promote the given account and return ``(user, created)``.

    Existing passwords are never overwritten: the supplied password is only
    applied to a new account or to one without a usable password.
    """
    User = get_user_model()
    username = (username or "").strip()
    email = (email or "").strip()

    if not username:
        raise ValueError("A username is required.")

    user = User.objects.select_for_update().filter(username__iexact=username).first()
    created = user is None

    if created:
        user = User(username=username, email=email, role="buyer")
    else:
        existing_email = (user.email or "").strip().lower()
        expected_email = email.lower()
        if expected_email and existing_email and existing_email != expected_email:
            raise SuperuserConflict(
                f"Username '{username}' already belongs to a different email address."
            )
        if expected_email:
            user.email = email

    user.is_staff = True
    user.is_superuser = True
    user.is_active = True
    user.is_verified = True

    if password and (created or not user.has_usable_password()):
        user.set_password(password)
    elif created:
        user.set_unusable_password()

    user.save()
    return user, created
