from datetime import timedelta
from pathlib import Path
import os
import sys

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

INSECURE_SECRET_KEY = "django-insecure-change-me"
# Settings are imported before the test runner changes DEBUG, so skip the
# production fail-fast guards while tests are being discovered and run.
RUNNING_TESTS = any(arg in {"test", "pytest"} for arg in sys.argv)

try:
    import environ
except ImportError:  # pragma: no cover
    environ = None

if environ is not None:
    env = environ.Env(
        DEBUG=(bool, False),
        SECRET_KEY=(str, INSECURE_SECRET_KEY),
        ALLOWED_HOSTS=(list, ["127.0.0.1", "localhost"]),
    )
    environ.Env.read_env(os.path.join(BASE_DIR, ".env"))

    def env_get(key, default=None):
        return env(key, default=default)
else:
    def env_get(key, default=None):
        return os.getenv(key, default)

SECRET_KEY = env_get("SECRET_KEY", INSECURE_SECRET_KEY)
DEBUG = str(env_get("DEBUG", "False")).lower() in {"1", "true", "yes", "on"}
_hosts = env_get("ALLOWED_HOSTS", "127.0.0.1,localhost")
ALLOWED_HOSTS = [h.strip() for h in (",".join(_hosts) if isinstance(_hosts, (list, tuple)) else str(_hosts)).split(",") if h.strip()]

if not DEBUG and not RUNNING_TESTS and SECRET_KEY == INSECURE_SECRET_KEY:
    raise ImproperlyConfigured(
        "SECRET_KEY must be set to a unique value when DEBUG is False."
    )

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "axes",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "channels",
    "accounts.apps.AccountsConfig",
    "products.apps.ProductsConfig",
    "payments.apps.PaymentsConfig",
    "subscriptions.apps.SubscriptionsConfig",
    "orders.apps.OrdersConfig",
    "chat.apps.ChatConfig",
    "notifications.apps.NotificationsConfig",
    "dashboards.apps.DashboardsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "accounts.security_headers.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "accounts.middleware.DefaultLocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "axes.middleware.AxesMiddleware",
    "accounts.mfa_middleware.OTPDeviceMiddleware",
    "accounts.middleware.TermsAcceptanceMiddleware",
    "accounts.mfa_middleware.AdminTwoFactorMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "MkulimaSystem.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.i18n",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "notifications.context_processors.unread_notifications",
                "chat.context_processors.unread_negotiations",
            ],
        },
    },
]

WSGI_APPLICATION = "MkulimaSystem.wsgi.application"
ASGI_APPLICATION = "MkulimaSystem.asgi.application"

def _env_bool(key, default):
    return str(env_get(key, default)).lower() in {"1", "true", "yes", "on"}


DATABASE_URL = env_get("DATABASE_URL", "")
DB_ENGINE = env_get("DB_ENGINE", "")
# Render Postgres supports TLS on internal connections but does not require
# it. Ask libpq to require TLS in production so credentials and rows never
# fall back to plaintext on the private network.
DB_SSL_REQUIRE = _env_bool("DB_SSL_REQUIRE", "False" if DEBUG else "True")

if DATABASE_URL:
    import dj_database_url

    _is_postgres = DATABASE_URL.startswith(("postgres://", "postgresql://"))
    DATABASES = {
        "default": dj_database_url.config(
            default=DATABASE_URL,
            conn_max_age=600,
            ssl_require=DB_SSL_REQUIRE and _is_postgres,
        )
    }
elif DB_ENGINE:
    _db_options = {}
    if DB_SSL_REQUIRE and "postgres" in DB_ENGINE:
        _db_options["sslmode"] = "require"
    DATABASES = {
        "default": {
            "ENGINE": DB_ENGINE,
            "NAME": env_get("DB_NAME"),
            "USER": env_get("DB_USER"),
            "PASSWORD": env_get("DB_PASSWORD"),
            "HOST": env_get("DB_HOST"),
            "PORT": env_get("DB_PORT"),
            **({"OPTIONS": _db_options} if _db_options else {}),
        }
    }
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

if not DEBUG and not RUNNING_TESTS and not DATABASE_URL and not DB_ENGINE:
    raise ImproperlyConfigured(
        "DATABASE_URL (or DB_ENGINE) must be set when DEBUG is False; refusing to fall back to SQLite."
    )

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

from django.utils.translation import gettext_lazy as _

LANGUAGE_CODE = "sw"
LANGUAGES = [
    ("sw", _("Kiswahili")),
    ("en", _("English")),
]
LANGUAGE_COOKIE_AGE = 60 * 60 * 24 * 365
LANGUAGE_COOKIE_SAMESITE = "Lax"
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Optional object storage (S3, Cloudflare R2, DigitalOcean Spaces, etc.).
# When a bucket is configured, uploads are stored remotely instead of on the
# ephemeral application filesystem.
AWS_ACCESS_KEY_ID = env_get("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = env_get("AWS_SECRET_ACCESS_KEY", "")
AWS_STORAGE_BUCKET_NAME = env_get("AWS_STORAGE_BUCKET_NAME", "")
AWS_S3_REGION_NAME = env_get("AWS_S3_REGION_NAME", "")
AWS_S3_ENDPOINT_URL = env_get("AWS_S3_ENDPOINT_URL", "")
AWS_S3_CUSTOM_DOMAIN = env_get("AWS_S3_CUSTOM_DOMAIN", "")
if AWS_STORAGE_BUCKET_NAME:
    _s3_options = {
        "bucket_name": AWS_STORAGE_BUCKET_NAME,
        "access_key": AWS_ACCESS_KEY_ID,
        "secret_key": AWS_SECRET_ACCESS_KEY,
        "region_name": AWS_S3_REGION_NAME,
        "endpoint_url": AWS_S3_ENDPOINT_URL,
        "custom_domain": AWS_S3_CUSTOM_DOMAIN,
        "querystring_auth": False,
        "default_acl": None,
    }
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {key: value for key, value in _s3_options.items() if value},
    }

CSRF_TRUSTED_ORIGINS = [o.strip() for o in str(env_get("CSRF_TRUSTED_ORIGINS", "")).split(",") if o.strip()]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURITY_CSP_ENABLED = _env_bool("SECURITY_CSP_ENABLED", "True")
if not DEBUG:
    SECURE_SSL_REDIRECT = _env_bool("SECURE_SSL_REDIRECT", "True")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(env_get("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = _env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", "False")
    SECURE_HSTS_PRELOAD = _env_bool("SECURE_HSTS_PRELOAD", "False")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_REDIRECT_URL = "dashboards:home"
LOGOUT_REDIRECT_URL = "accounts:login"
LOGIN_URL = "accounts:login"
AUTH_USER_MODEL = "accounts.User"

# Login throttling. Axes records failures by username and client IP and locks
# repeated attempts for a short cooldown period.
AUTHENTICATION_BACKENDS = [
    "accounts.auth_backends.RequestAwareAxesBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AXES_FAILURE_LIMIT = int(env_get("AXES_FAILURE_LIMIT", "5"))
AXES_COOLOFF_TIME = timedelta(minutes=int(env_get("AXES_COOLOFF_MINUTES", "15")))
AXES_LOCKOUT_PARAMETERS = ["username", "ip_address"]
AXES_RESET_ON_SUCCESS = True
AXES_IPWARE_META_PRECEDENCE_ORDER = ("HTTP_CF_CONNECTING_IP", "REMOTE_ADDR")
AXES_IPWARE_PROXY_COUNT = None
AXES_LOCKOUT_URL = None

# Django admin requires a verified TOTP device in addition to the password.
ADMIN_2FA_REQUIRED = _env_bool("ADMIN_2FA_REQUIRED", "True")
OTP_TOTP_ISSUER = env_get("OTP_TOTP_ISSUER", "Mavuno Digital")

PAYMENT_GATEWAY_ENABLED = str(env_get("PAYMENT_GATEWAY_ENABLED", "False")).lower() in {"1","true","yes","on"}
PYTHON_GATEWAY_URL = env_get("PYTHON_GATEWAY_URL", "")
PAYMENT_API_TOKEN = env_get("PAYMENT_API_TOKEN", "")
PAYMENT_WEBHOOK_SECRET = env_get("PAYMENT_WEBHOOK_SECRET", "")

# Product image moderation. When an OpenAI-compatible key is configured, uploads
# are checked for unsafe content and for agriculture relevance before saving.
# Set IMAGE_MODERATION_REQUIRED=True to reject uploads when review is unavailable.
OPENAI_API_KEY = env_get("OPENAI_API_KEY", "") or env_get("IMAGE_MODERATION_API_KEY", "")
OPENAI_BASE_URL = env_get("OPENAI_BASE_URL", "https://api.openai.com/v1")
IMAGE_MODERATION_MODEL = env_get("IMAGE_MODERATION_MODEL", "omni-moderation-latest")
IMAGE_CLASSIFICATION_MODEL = env_get("IMAGE_CLASSIFICATION_MODEL", "gpt-4.1-mini")
IMAGE_MODERATION_REQUIRED = str(env_get("IMAGE_MODERATION_REQUIRED", "False")).lower() in {"1", "true", "yes", "on"}
IMAGE_MODERATION_TIMEOUT = int(env_get("IMAGE_MODERATION_TIMEOUT", 20))

REDIS_URL = env_get("REDIS_URL", "")
if REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [REDIS_URL]},
        }
    }
else:
    # Safe single-process default for local development and small deployments.
    # Configure REDIS_URL for multiple workers or multiple instances.
    CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    }

EMAIL_BACKEND = str(env_get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")).strip()
EMAIL_HOST = str(env_get("EMAIL_HOST", "")).strip()
EMAIL_PORT = int(env_get("EMAIL_PORT", 587))
EMAIL_USE_TLS = str(env_get("EMAIL_USE_TLS", "True")).strip().lower() in {"1", "true", "yes", "on"}
EMAIL_USE_SSL = str(env_get("EMAIL_USE_SSL", "False")).strip().lower() in {"1", "true", "yes", "on"}
EMAIL_HOST_USER = str(env_get("EMAIL_HOST_USER", "")).strip()
EMAIL_HOST_PASSWORD = str(env_get("EMAIL_HOST_PASSWORD", "")).strip()
EMAIL_TIMEOUT = int(env_get("EMAIL_TIMEOUT", 20))
DEFAULT_FROM_EMAIL = str(env_get("DEFAULT_FROM_EMAIL", "")).strip() or EMAIL_HOST_USER or "noreply@example.com"

# HTTPS email relays avoid SMTP port blocks and Brevo's SMTP IP allowlist
# errors (525 5.7.1 Unauthorized IP address). Precedence: Apps Script
# webhook (EMAIL_WEBHOOK_URL) > Brevo API (BREVO_API_KEY) > SMTP.
EMAIL_WEBHOOK_URL = str(env_get("EMAIL_WEBHOOK_URL", "")).strip()
EMAIL_WEBHOOK_TOKEN = str(env_get("EMAIL_WEBHOOK_TOKEN", "")).strip()
EMAIL_WEBHOOK_FROM_NAME = str(env_get("EMAIL_WEBHOOK_FROM_NAME", "Mavuno Digital")).strip() or "Mavuno Digital"
BREVO_API_KEY = str(env_get("BREVO_API_KEY", "")).strip()
BREVO_API_URL = str(env_get("BREVO_API_URL", "https://api.brevo.com/v3/smtp/email")).strip()
BREVO_API_TIMEOUT = int(env_get("BREVO_API_TIMEOUT", 30))
if EMAIL_WEBHOOK_URL:
    EMAIL_BACKEND = "notifications.email_backend.WebhookEmailBackend"
elif BREVO_API_KEY:
    EMAIL_BACKEND = "notifications.email_backend.BrevoApiEmailBackend"

