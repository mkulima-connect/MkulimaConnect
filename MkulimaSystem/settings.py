from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent

try:
    import environ
except ImportError:  # pragma: no cover
    environ = None

if environ is not None:
    env = environ.Env(
        DEBUG=(bool, False),
        SECRET_KEY=(str, "django-insecure-change-me"),
        ALLOWED_HOSTS=(list, ["127.0.0.1", "localhost"]),
    )
    environ.Env.read_env(os.path.join(BASE_DIR, ".env"))

    def env_get(key, default=None):
        return env(key, default=default)
else:
    def env_get(key, default=None):
        return os.getenv(key, default)

SECRET_KEY = env_get("SECRET_KEY", "django-insecure-change-me")
DEBUG = str(env_get("DEBUG", "False")).lower() in {"1", "true", "yes", "on"}
_hosts = env_get("ALLOWED_HOSTS", "127.0.0.1,localhost")
ALLOWED_HOSTS = [h.strip() for h in (",".join(_hosts) if isinstance(_hosts, (list, tuple)) else str(_hosts)).split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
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
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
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
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "MkulimaSystem.wsgi.application"
ASGI_APPLICATION = "MkulimaSystem.asgi.application"

DATABASE_URL = env_get("DATABASE_URL", "")
if DATABASE_URL:
    import dj_database_url
    DATABASES = {"default": dj_database_url.config(default=DATABASE_URL, conn_max_age=600)}
elif env_get("DB_ENGINE"):
    DATABASES = {
        "default": {
            "ENGINE": env_get("DB_ENGINE"),
            "NAME": env_get("DB_NAME"),
            "USER": env_get("DB_USER"),
            "PASSWORD": env_get("DB_PASSWORD"),
            "HOST": env_get("DB_HOST"),
            "PORT": env_get("DB_PORT"),
        }
    }
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

from django.utils.translation import gettext_lazy as _

LANGUAGE_CODE = "en"
LANGUAGES = [
    ("en", _("English")),
    ("sw", _("Swahili")),
]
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

CSRF_TRUSTED_ORIGINS = [o.strip() for o in str(env_get("CSRF_TRUSTED_ORIGINS", "")).split(",") if o.strip()]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if not DEBUG:
    SECURE_SSL_REDIRECT = str(env_get("SECURE_SSL_REDIRECT", "True")).lower() in {"1","true","yes","on"}
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(env_get("SECURE_HSTS_SECONDS", "0"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = str(env_get("SECURE_HSTS_INCLUDE_SUBDOMAINS", "False")).lower() in {"1","true","yes","on"}
    SECURE_HSTS_PRELOAD = str(env_get("SECURE_HSTS_PRELOAD", "False")).lower() in {"1","true","yes","on"}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_REDIRECT_URL = "dashboards:home"
LOGOUT_REDIRECT_URL = "accounts:login"
LOGIN_URL = "accounts:login"
AUTH_USER_MODEL = "accounts.User"

PAYMENT_GATEWAY_ENABLED = str(env_get("PAYMENT_GATEWAY_ENABLED", "False")).lower() in {"1","true","yes","on"}
PYTHON_GATEWAY_URL = env_get("PYTHON_GATEWAY_URL", "")
PAYMENT_API_TOKEN = env_get("PAYMENT_API_TOKEN", "")
PAYMENT_WEBHOOK_SECRET = env_get("PAYMENT_WEBHOOK_SECRET", "")

REDIS_URL = env_get("REDIS_URL", "redis://127.0.0.1:6379/0")
CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer", "CONFIG": {"hosts": [REDIS_URL]}}}

EMAIL_BACKEND = env_get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env_get("EMAIL_HOST", "")
EMAIL_PORT = int(env_get("EMAIL_PORT", 587))
EMAIL_USE_TLS = str(env_get("EMAIL_USE_TLS", "True")).lower() in {"1", "true", "yes", "on"}
EMAIL_HOST_USER = env_get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env_get("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = env_get("DEFAULT_FROM_EMAIL", "noreply@example.com")

