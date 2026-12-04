"""Base Django settings for Ohlad Access Governance & JIT Provisioning Platform."""

import os
import sys
from pathlib import Path

import environ

# backend/ directory
BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BASE_DIR.parent))

env = environ.Env(
    DEBUG=(bool, False),
)

environ.Env.read_env(os.path.join(BASE_DIR, ".env"))

SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "testserver"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "simple_history",
    "encrypted_model_fields",
    "drf_spectacular",
    "apps.core.apps.CoreConfig",
    "apps.users.apps.UsersConfig",
    "apps.systems.apps.SystemsConfig",
    "apps.reviews.apps.ReviewsConfig",
    "apps.audit.apps.AuditConfig",
    "guardian",
]

AUTHENTICATION_BACKENDS = (
    "django.contrib.auth.backends.ModelBackend",
    "guardian.backends.ObjectPermissionBackend",
)

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
    "apps.core.middleware.TenantMiddleware",
    "apps.core.middleware.FullStackAuditMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database: Honors DATABASE_URL (PostgreSQL in Docker VM) with SQLite fallback for local dev
_default_sqlite_url = f"sqlite:///{BASE_DIR / 'db.sqlite3'}"
if not os.environ.get("DATABASE_URL") and os.environ.get("DB_HOST"):
    os.environ["DATABASE_URL"] = (
        f"postgres://{os.environ.get('DB_USER', 'ohlad')}:{os.environ.get('DB_PASSWORD', '')}"
        f"@{os.environ.get('DB_HOST', 'db')}:{os.environ.get('DB_PORT', '5432')}/{os.environ.get('DB_NAME', 'ohlad')}"
    )

DATABASES = {"default": env.db("DATABASE_URL", default=_default_sqlite_url)}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Field-Level Encryption Key
try:
    from apps.core.services.secrets_service import SecretsManager

    FIELD_ENCRYPTION_KEY = SecretsManager().get_encryption_key("FIELD_ENCRYPTION_KEY")
except Exception:
    FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default=None)

if not FIELD_ENCRYPTION_KEY and not DEBUG:
    raise ValueError("CRITICAL: FIELD_ENCRYPTION_KEY is missing in production environment.")

# ChatOps & Base URLs
SLACK_BOT_TOKEN = env("SLACK_BOT_TOKEN", default=None)
SLACK_SIGNING_SECRET = env("SLACK_SIGNING_SECRET", default=None)
SLACK_DEFAULT_APPROVAL_CHANNEL = env("SLACK_DEFAULT_APPROVAL_CHANNEL", default=None)
TEAMS_SIGNING_SECRET = env("TEAMS_SIGNING_SECRET", default=None)
BASE_URL = env("BASE_URL", default="http://localhost:8000")

# ITSM / Ticketing Integrations (Jira & ServiceNow)
JIRA_BASE_URL = env("JIRA_BASE_URL", default=None)
JIRA_USER_EMAIL = env("JIRA_USER_EMAIL", default=None)
JIRA_API_TOKEN = env("JIRA_API_TOKEN", default=None)
JIRA_PROJECT_KEY = env("JIRA_PROJECT_KEY", default="SEC")
SERVICENOW_INSTANCE_URL = env("SERVICENOW_INSTANCE_URL", default=None)
SERVICENOW_USERNAME = env("SERVICENOW_USERNAME", default=None)
SERVICENOW_PASSWORD = env("SERVICENOW_PASSWORD", default=None)

# Declarative Connector SSRF Safety
ALLOW_PRIVATE_CONNECTOR_URLS = env.bool("ALLOW_PRIVATE_CONNECTOR_URLS", default=False)

from datetime import timedelta

# Reverse Proxy Support
NUM_PROXIES = env.int("NUM_PROXIES", default=1)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
USE_X_FORWARDED_PORT = True

AUTH_USER_MODEL = "users.User"
AUTH_PASSWORD_LOGIN_ENABLED = env.bool("AUTH_PASSWORD_LOGIN_ENABLED", default=True)
OIDC_ISSUER_URL = env("OIDC_ISSUER_URL", default=None)
OIDC_CLIENT_ID = env("OIDC_CLIENT_ID", default=None)
OIDC_CLIENT_SECRET = env("OIDC_CLIENT_SECRET", default=None)
OIDC_PROVIDER_NAME = env("OIDC_PROVIDER_NAME", default="Single Sign-On")
OIDC_AUTO_PROVISION_ORG_ID = env("OIDC_AUTO_PROVISION_ORG_ID", default=None)
OIDC_DEFAULT_ROLE = env("OIDC_DEFAULT_ROLE", default="ANALYST")

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=30)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_DAYS", default=7)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Ohlad Access Review & Provisioning API",
    "DESCRIPTION": "Continuous Access Governance, Real-Time Connector Studio & JML Provisioning Platform",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# AI Provider Optionality ('none' for 100% air-gapped deterministic mode, 'gemini' for Vertex AI)
AI_PROVIDER = env("AI_PROVIDER", default="gemini")
VERTEX_PROJECT_ID = env("VERTEX_PROJECT_ID", default=None)
VERTEX_LOCATION = env("VERTEX_LOCATION", default="global")
VERTEX_MODEL_NAME = env("VERTEX_MODEL_NAME", default="gemini-2.5-flash")

CORS_ALLOW_CREDENTIALS = True
CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS",
    default=["http://localhost:8080", "http://localhost:3000"],
)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "[%(asctime)s] %(levelname)s [%(name)s:%(lineno)s] %(message)s"},
        "json": {
            "()": "pythonjsonlogger.json.JsonFormatter",
            "format": "%(asctime)s %(levelname)s %(name)s %(lineno)s %(message)s",
        },
    },
    "handlers": {
        "console": {
            "level": "INFO",
            "class": "logging.StreamHandler",
            "formatter": "verbose" if DEBUG else "json",
        },
    },
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": True},
        "apps": {"handlers": ["console"], "level": "INFO", "propagate": True},
        "ohlad.audit.traffic": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}

# Celery & Celery Beat Periodic Schedules
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/0")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"

CELERY_BEAT_SCHEDULE = {
    "auto-expire-access-grants-every-60s": {
        "task": "apps.reviews.tasks.auto_expire_access_grants",
        "schedule": 60.0,
    },
    "process-review-schedules-every-900s": {
        "task": "apps.reviews.tasks.process_schedules",
        "schedule": 900.0,
    },
    "reconcile-remediation-tickets-every-300s": {
        "task": "apps.reviews.tasks.reconcile_remediation_tickets",
        "schedule": 300.0,
    },
    "sweep-expired-exception-approvals-every-300s": {
        "task": "apps.reviews.tasks.sweep_expired_exception_approvals",
        "schedule": 300.0,
    },
    "send-pending-sync-reminders-every-3600s": {
        "task": "apps.reviews.tasks.send_pending_sync_reminders",
        "schedule": 3600.0,
    },
}
