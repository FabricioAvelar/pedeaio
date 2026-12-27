from .base import *

import dj_database_url

DEBUG = False

EMAIL_BACKEND = config('EMAIL_BACKEND', default='') or 'django.core.mail.backends.smtp.EmailBackend'

ALLOWED_HOSTS = config("ALLOWED_HOSTS", cast=Csv())
CSRF_TRUSTED_ORIGINS = config("CSRF_TRUSTED_ORIGINS", cast=Csv())

DATABASE_URL = os.environ.get("DATABASE_URL")

if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=600
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # mantenha aqui o que você já usa para os estáticos (whitenoise)
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

if config("S3_BUCKET_NAME", default=""):
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": config("S3_BUCKET_NAME"),
            "access_key": config("S3_ACCESS_KEY"),
            "secret_key": config("S3_SECRET_KEY"),
            "endpoint_url": config("S3_ENDPOINT_URL"),
            "region_name": config("S3_REGION", default="auto"),
            "querystring_auth": False,   # links públicos, sem assinatura temporária
            "default_acl": None,
            "file_overwrite": False,
        },
    }

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# 1 ano. Depois que o HTTPS estiver estavel, avalie SECURE_HSTS_INCLUDE_SUBDOMAINS;
# nao ative PRELOAD em dominio *.onrender.com (a lista de preload exige dominio proprio)
SECURE_HSTS_SECONDS = 31536000
