"""
Django settings for the RT Marketing project.

Sensitive / environment-specific values are read from the `.env` file
via python-decouple (see `.env.example`).
"""

from datetime import timedelta
from pathlib import Path
from urllib.parse import urlparse

from celery.schedules import crontab
from decouple import Csv, config

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------

SECRET_KEY = config('SECRET_KEY')

DEBUG = config('DEBUG', default=False, cast=bool)

ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='127.0.0.1,localhost', cast=Csv())

CSRF_TRUSTED_ORIGINS = config('CSRF_TRUSTED_ORIGINS', default='', cast=Csv())


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------

DJANGO_APPS = [
    'modeltranslation',  # must come before django.contrib.admin
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.postgres',
]

THIRD_PARTY_APPS = [
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'django_filters',
    'drf_spectacular',
    'django_otp',
    'django_otp.plugins.otp_totp',
    'axes',
    'storages',
]

LOCAL_APPS = [
    'apps.core',
    'apps.accounts',
    'apps.audit',
    'apps.companies',
    'apps.archive',
    'apps.content',
    'apps.portfolio',
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'apps.core.middleware.QueryLanguageMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    # Must be last: turns locked-out login attempts into a lockout response.
    'axes.middleware.AxesMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'


# ---------------------------------------------------------------------------
# Database (PostgreSQL — the `db` service in docker-compose.yml)
# ---------------------------------------------------------------------------

DATABASES = {
    'default': {
        'ENGINE': config('DB_ENGINE', default='django.db.backends.postgresql'),
        'NAME': config('DB_NAME', default='rt_db'),
        'USER': config('DB_USER', default='rt_user'),
        'PASSWORD': config('DB_PASSWORD', default='rt_password'),
        'HOST': config('DB_HOST', default='localhost'),
        'PORT': config('DB_PORT', default='5432'),
        'CONN_MAX_AGE': config('DB_CONN_MAX_AGE', default=60, cast=int),
    }
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# ---------------------------------------------------------------------------
# Cache & Celery (Redis)
# ---------------------------------------------------------------------------

REDIS_URL = config('REDIS_URL', default='redis://localhost:6379/0')

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': config('CACHE_URL', default='redis://localhost:6379/1'),
        'KEY_PREFIX': 'rt',
    }
}

# Public API responses are cached in Redis and invalidated on every content change.
PUBLIC_CACHE_TIMEOUT = config('PUBLIC_CACHE_TIMEOUT', default=600, cast=int)

CELERY_BROKER_URL = REDIS_URL
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 4 * 60 * 60
CELERY_TASK_ALWAYS_EAGER = config('CELERY_TASK_ALWAYS_EAGER', default=False, cast=bool)
CELERY_TIMEZONE = config('TIME_ZONE', default='Asia/Riyadh')
CELERY_BEAT_SCHEDULE = {
    'purge-expired-trash': {
        'task': 'apps.archive.tasks.purge_expired_trash',
        'schedule': crontab(hour=3, minute=0),
    },
    'cleanup-stale-uploads': {
        'task': 'apps.archive.tasks.cleanup_stale_uploads',
        'schedule': crontab(minute=15),
    },
}


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

AUTH_USER_MODEL = 'accounts.User'

AUTHENTICATION_BACKENDS = [
    # django-axes must be first so it can block locked-out credentials.
    'axes.backends.AxesStandaloneBackend',
    'django.contrib.auth.backends.ModelBackend',
]

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 10}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Two-factor authentication (TOTP via django-otp). When True, every dashboard
# endpoint requires a token obtained after verifying a TOTP code.
TOTP_REQUIRED = config('TOTP_REQUIRED', default=True, cast=bool)
OTP_TOTP_ISSUER = 'RT Marketing'
LOGIN_OTP_TOKEN_MAX_AGE = 300  # seconds between password step and OTP step

# Brute-force protection (django-axes): lock the account after 5 failed attempts.
AXES_FAILURE_LIMIT = config('AXES_FAILURE_LIMIT', default=5, cast=int)
AXES_COOLOFF_TIME = timedelta(minutes=config('AXES_COOLOFF_MINUTES', default=30, cast=int))
AXES_LOCKOUT_PARAMETERS = ['username']
# LoginView calls authenticate(username=<email>); axes would otherwise read USERNAME_FIELD ('email').
AXES_USERNAME_FORM_FIELD = 'username'
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_CALLABLE = 'apps.accounts.lockout.lockout_response'
AXES_IPWARE_META_PRECEDENCE_ORDER = ['HTTP_CF_CONNECTING_IP', 'HTTP_X_FORWARDED_FOR', 'REMOTE_ADDR']

# Read the client IP from CF-Connecting-IP / X-Forwarded-For (only behind a trusted proxy).
TRUST_PROXY_HEADERS = config('TRUST_PROXY_HEADERS', default=False, cast=bool)


# ---------------------------------------------------------------------------
# Internationalization (Arabic default + English)
# ---------------------------------------------------------------------------

LANGUAGE_CODE = config('LANGUAGE_CODE', default='ar')

LANGUAGES = [
    ('ar', 'العربية'),
    ('en', 'English'),
]

LOCALE_PATHS = [BASE_DIR / 'locale']

TIME_ZONE = config('TIME_ZONE', default='Asia/Riyadh')

USE_I18N = True

USE_TZ = True

MODELTRANSLATION_DEFAULT_LANGUAGE = 'ar'
MODELTRANSLATION_LANGUAGES = ('ar', 'en')
MODELTRANSLATION_FALLBACK_LANGUAGES = {'default': ('ar', 'en')}


# ---------------------------------------------------------------------------
# File storage (MinIO / any S3-compatible service)
# ---------------------------------------------------------------------------
# Two buckets:
#   * private (S3_PRIVATE_BUCKET): the companies archive — reachable only via
#     short-lived presigned URLs issued by the API after a permission check.
#   * public  (S3_PUBLIC_BUCKET): website images (logos, team, blog) and the
#     resized copies of published portfolio media.

S3_ENDPOINT_URL = config('S3_ENDPOINT_URL', default='http://localhost:9000')
# Endpoint the browser uses — presigned URLs are signed against this host.
S3_PUBLIC_ENDPOINT_URL = config('S3_PUBLIC_ENDPOINT_URL', default='http://localhost:9000')
S3_ACCESS_KEY = config('S3_ACCESS_KEY', default='rtminio')
S3_SECRET_KEY = config('S3_SECRET_KEY', default='rtminio-secret-key')
S3_REGION = config('S3_REGION', default='us-east-1')
S3_PRIVATE_BUCKET = config('S3_PRIVATE_BUCKET', default='rt-archive')
S3_PUBLIC_BUCKET = config('S3_PUBLIC_BUCKET', default='rt-public')
S3_SSE_ENABLED = config('S3_SSE_ENABLED', default=False, cast=bool)
PUBLIC_MEDIA_BASE_URL = config(
    'PUBLIC_MEDIA_BASE_URL',
    default=f"{S3_PUBLIC_ENDPOINT_URL.rstrip('/')}/{S3_PUBLIC_BUCKET}",
).rstrip('/')

_public_media = urlparse(PUBLIC_MEDIA_BASE_URL)

STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = f'{PUBLIC_MEDIA_BASE_URL}/'

STORAGES = {
    # Website images uploaded from the dashboard (public bucket).
    'default': {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'bucket_name': S3_PUBLIC_BUCKET,
            'endpoint_url': S3_ENDPOINT_URL,
            'access_key': S3_ACCESS_KEY,
            'secret_key': S3_SECRET_KEY,
            'region_name': S3_REGION,
            'signature_version': 's3v4',
            'addressing_style': 'path',
            'querystring_auth': False,
            'file_overwrite': False,
            'default_acl': None,
            'custom_domain': f'{_public_media.netloc}{_public_media.path}',
            'url_protocol': f'{_public_media.scheme}:',
            'object_parameters': {'CacheControl': 'public, max-age=31536000, immutable'},
        },
    },
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}

# Archive uploads go straight from the browser to MinIO in 50MB parts.
ARCHIVE_MAX_UPLOAD_SIZE = config('ARCHIVE_MAX_UPLOAD_SIZE', default=20 * 1024 ** 3, cast=int)  # 20 GB
ARCHIVE_UPLOAD_PART_SIZE = 50 * 1024 * 1024
ARCHIVE_UPLOAD_URL_EXPIRY = config('ARCHIVE_UPLOAD_URL_EXPIRY', default=60 * 60, cast=int)
ARCHIVE_DOWNLOAD_URL_EXPIRY = config('ARCHIVE_DOWNLOAD_URL_EXPIRY', default=15 * 60, cast=int)
ARCHIVE_TRASH_RETENTION_DAYS = 30
ARCHIVE_STALE_UPLOAD_HOURS = 48
FILE_PROCESSING_TMP = config('FILE_PROCESSING_TMP', default='/tmp')
FFMPEG_TIMEOUT = config('FFMPEG_TIMEOUT', default=60 * 60, cast=int)
IMAGE_MAX_PIXELS = 300_000_000

# Virus scanning (ClamAV daemon, `clamav` service — enable with `./local.sh up --scan`).
CLAMAV_ENABLED = config('CLAMAV_ENABLED', default=False, cast=bool)
CLAMAV_HOST = config('CLAMAV_HOST', default='clamav')
CLAMAV_PORT = config('CLAMAV_PORT', default=3310, cast=int)
CLAMAV_TIMEOUT = config('CLAMAV_TIMEOUT', default=600, cast=int)
CLAMAV_MAX_SCAN_SIZE = config('CLAMAV_MAX_SCAN_SIZE', default=4000 * 1024 * 1024, cast=int)


# ---------------------------------------------------------------------------
# Frontends (Next.js website + dashboard)
# ---------------------------------------------------------------------------

SITE_URL = config('SITE_URL', default='http://localhost:3000')
DASHBOARD_URL = config('DASHBOARD_URL', default='http://localhost:3001')
# Next.js on-demand revalidation endpoint, called after every content change.
FRONTEND_REVALIDATE_URL = config('FRONTEND_REVALIDATE_URL', default='')
FRONTEND_REVALIDATE_SECRET = config('FRONTEND_REVALIDATE_SECRET', default='')
# Cloudflare Turnstile for the contact form (empty = verification disabled).
TURNSTILE_SECRET_KEY = config('TURNSTILE_SECRET_KEY', default='')
# Who gets an email for each contact form message (empty = all admins & content managers).
CONTACT_NOTIFY_EMAILS = config('CONTACT_NOTIFY_EMAILS', default='', cast=Csv())


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------

DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default='RT Marketing <no-reply@rtmarketing.com>')

MAILERS = {
    'default': {
        'BACKEND': config('EMAIL_BACKEND', default='django.core.mail.backends.console.EmailBackend'),
    },
}

if config('EMAIL_HOST', default=''):
    MAILERS['default']['OPTIONS'] = {
        'host': config('EMAIL_HOST'),
        'port': config('EMAIL_PORT', default=587, cast=int),
        'username': config('EMAIL_HOST_USER', default=''),
        'password': config('EMAIL_HOST_PASSWORD', default=''),
        'use_tls': config('EMAIL_USE_TLS', default=True, cast=bool),
    }


# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    # Dashboard by default: active employee + verified 2FA. Public views opt out explicitly.
    'DEFAULT_PERMISSION_CLASSES': [
        'apps.core.permissions.IsStaffMember',
    ],
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_PAGINATION_CLASS': 'apps.core.pagination.StandardPagination',
    'PAGE_SIZE': 10,
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': '120/min',
        'user': '1200/min',
        'login': '10/min',
        'otp': '10/min',
        'password_reset': '5/hour',
        'contact': '5/hour',
    },
    'EXCEPTION_HANDLER': 'apps.core.exceptions.exception_handler',
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=config('JWT_ACCESS_MINUTES', default=60, cast=int)),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=config('JWT_REFRESH_DAYS', default=7, cast=int)),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'RT Marketing API',
    'DESCRIPTION': 'Backend API for the RT Marketing website, dashboard and secure archive.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'COMPONENT_SPLIT_REQUEST': True,
    'SCHEMA_PATH_PREFIX': r'/api/v1',
    'SERVE_PERMISSIONS': (
        ['rest_framework.permissions.AllowAny'] if DEBUG else ['rest_framework.permissions.IsAdminUser']
    ),
}


# ---------------------------------------------------------------------------
# CORS (frontend origins)
# ---------------------------------------------------------------------------

CORS_ALLOWED_ORIGINS = config(
    'CORS_ALLOWED_ORIGINS',
    default='http://localhost:3000,http://localhost:3001',
    cast=Csv(),
)


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
X_FRAME_OPTIONS = 'DENY'

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = config('SECURE_SSL_REDIRECT', default=True, cast=bool)
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True


# ---------------------------------------------------------------------------
# Logging & monitoring
# ---------------------------------------------------------------------------

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': 'INFO'},
}

SENTRY_DSN = config('SENTRY_DSN', default='')
if SENTRY_DSN:
    import sentry_sdk

    sentry_sdk.init(dsn=SENTRY_DSN, traces_sample_rate=0.1, send_default_pii=False)
