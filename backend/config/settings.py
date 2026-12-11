
from pathlib import Path
import os

from django.core.exceptions import ImproperlyConfigured

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Templates and static source files live in the frontend folder, next to backend.
FRONTEND_DIR = Path(os.environ.get('FRONTEND_DIR', BASE_DIR.parent / 'frontend'))


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/3.2/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ['SECRET_KEY']

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'False').lower() == 'true'
if not DEBUG and SECRET_KEY.startswith('change-me'):
    raise ImproperlyConfigured('Set SECRET_KEY in .env to a long random string before going live.')

ALLOWED_HOSTS = os.environ.get('ALLOWED_HOSTS', '127.0.0.1,localhost').split(',')

# Address of the site. Links in emails start with it. An https address also turns on the secure settings below.
SITE_URL = os.environ.get('SITE_URL', 'http://localhost:8000').rstrip('/')
if SITE_URL.startswith('https://'):
    # nginx passes on how the visitor reached the site
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    CSRF_TRUSTED_ORIGINS = [SITE_URL]
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'  # the maps need to know the site



# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'social_django', # add this
    'django.contrib.gis',


    'channels',
    'homepage',
    'account',
    'leaflet',
    'rest_framework',
     'payment',
     'bookings',
     'workspace',
     'trust',
     'growth',
     'insights'
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'growth.middleware.english_workspace',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'
AUTH_USER_MODEL = 'account.User'
LOGIN_URL = 'account:sign_in'
LOGIN_REDIRECT_URL = '/'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [
            FRONTEND_DIR / 'templates' / 'shared',
            FRONTEND_DIR / 'templates' / 'homepage',
            FRONTEND_DIR / 'templates' / 'account',
            FRONTEND_DIR / 'templates' / 'payment',
            FRONTEND_DIR / 'templates' / 'bookings',
            FRONTEND_DIR / 'templates' / 'workspace',
            FRONTEND_DIR / 'templates' / 'trust',
            FRONTEND_DIR / 'templates' / 'insights',
            FRONTEND_DIR / 'templates' / 'growth',
        ],
        'APP_DIRS': True,
        'OPTIONS': {
            # So every template can use trans, blocktrans and tr
            'builtins': ['django.templatetags.i18n', 'growth.templatetags.words'],
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.template.context_processors.i18n',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'homepage.context_processors.saved_rooms',
                'bookings.context_processors.unread',
                'homepage.context_processors.site',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

# add this
AUTHENTICATION_BACKENDS = [
    'social_core.backends.facebook.FacebookOAuth2',
    'django.contrib.auth.backends.ModelBackend',
]

SOCIAL_AUTH_FACEBOOK_KEY = os.environ.get('SOCIAL_AUTH_FACEBOOK_KEY', '')        # App ID
SOCIAL_AUTH_FACEBOOK_SECRET = os.environ.get('SOCIAL_AUTH_FACEBOOK_SECRET', '')
# Database
# https://docs.djangoproject.com/en/3.2/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.contrib.gis.db.backends.postgis',
        'NAME': os.environ.get('DB_NAME', 'rentobay'),
        'USER': os.environ.get('DB_USER', 'rentobay'),
        'PASSWORD': os.environ['DB_PASSWORD'],
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        'PORT': os.environ.get('DB_PORT', '5432'),
    }
}


# Password validation
# https://docs.djangoproject.com/en/3.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379')
CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': REDIS_URL + '/1'},
}
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            # The layer waits 5 seconds at a time for news, which is also when the Redis client gives up by itself
            'hosts': [{'address': REDIS_URL, 'socket_timeout': 30}],
        },
    },
}

# Internationalization
# https://docs.djangoproject.com/en/3.2/topics/i18n/

LANGUAGE_CODE = 'en'
LANGUAGES = [('en', 'English'), ('sw', 'Kiswahili')]
LOCALE_PATHS = [BASE_DIR / 'locale']
# Django has no number format for Swahili. This writes 60,000 in both languages
NUMBER_GROUPING = 3

TIME_ZONE = 'Africa/Nairobi'

USE_I18N = True

USE_TZ = True


LEAFLET_WIDGET_ATTRS = {
   'map_height': '500px',
   'map_width': '100%',
   'display_raw': 'true',
   'map_srid': 4326,
}

LEAFLET_CONFIG = {
       'DEFAULT_CENTER': (0.023, 36.87),
       'DEFAULT_ZOOM':5,
        'MAX_ZOOM': 20,
        'MIN_ZOOM':1,
        'SCALE': 'both',
        'ATTRIBUTION_PREFIX': 'Powered by Rentobay Ltd',
}


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/3.2/howto/static-files/

# development


STATIC_URL = '/static/'
STATICFILES_DIRS = [
    FRONTEND_DIR / 'static',
]

STATIC_ROOT = os.path.join('static_cdn')

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join('media_cdn')
# IDs and title deeds that people send. Never under MEDIA_ROOT, which everybody can read
PRIVATE_ROOT = os.environ.get('PRIVATE_ROOT', 'private')

# Default primary key field type
# https://docs.djangoproject.com/en/3.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
# Set to django.core.mail.backends.console.EmailBackend to print emails to the logs instead of sending them.
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
EMAIL_USE_TLS = True
EMAIL_HOST = 'smtp.gmail.com'
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_PORT = 587
EMAIL_TIMEOUT = 20
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER or 'webmaster@localhost'
# Where the messages of the contact page go, and what that page shows. Empty ones are left out.
CONTACT_EMAIL = os.environ.get('CONTACT_EMAIL', '')
CONTACT_PHONE = os.environ.get('CONTACT_PHONE', '')
CONTACT_ADDRESS = os.environ.get('CONTACT_ADDRESS', '')

# Who hears about errors, see insights/watch.py
ALERT_EMAIL = os.environ.get('ALERT_EMAIL', '').strip()
ADMINS = [('Rentobay', ALERT_EMAIL)] if ALERT_EMAIL else []
SERVER_EMAIL = DEFAULT_FROM_EMAIL
EMAIL_SUBJECT_PREFIX = '[Rentobay] '
# Only set on a live server, see docker-compose.live.yml
BACKUP_DIR = os.environ.get('BACKUP_DIR', '')

# Lets Claude read what people type in the search box when our own rules do not understand it, see homepage/sentence.py.
# Empty turns it off
AI_KEY = os.environ.get('AI_KEY', '').strip()
AI_MODEL = os.environ.get('AI_MODEL', '').strip() or 'claude-opus-5-5'

# M-Pesa. payment/mpesa.py explains the modes
MPESA_MODE = os.environ.get('MPESA_MODE', '').strip().lower() or ('demo' if DEBUG else 'off')
MPESA_CONSUMER_KEY = os.environ.get('MPESA_CONSUMER_KEY', '')
MPESA_CONSUMER_SECRET = os.environ.get('MPESA_CONSUMER_SECRET', '')
MPESA_PASSKEY = os.environ.get('MPESA_PASSKEY', '')
MPESA_SHORTCODE = os.environ.get('MPESA_SHORTCODE', '') or ('174379' if MPESA_MODE == 'sandbox' else '')
MPESA_TILL = os.environ.get('MPESA_TILL', '')
MPESA_CALLBACK_BASE = os.environ.get('MPESA_CALLBACK_BASE', '').rstrip('/') or SITE_URL
if MPESA_MODE not in ('off', 'demo', 'sandbox', 'live'):
    raise ImproperlyConfigured('MPESA_MODE in .env must be off, demo, sandbox or live.')
if MPESA_MODE == 'demo' and not DEBUG:
    raise ImproperlyConfigured('MPESA_MODE=demo marks everything as paid, so it only works with DEBUG=True.')
if MPESA_MODE in ('sandbox', 'live'):
    if not all((MPESA_CONSUMER_KEY, MPESA_CONSUMER_SECRET, MPESA_PASSKEY, MPESA_SHORTCODE)):
        raise ImproperlyConfigured('M-Pesa needs MPESA_CONSUMER_KEY, MPESA_CONSUMER_SECRET, MPESA_PASSKEY and MPESA_SHORTCODE in .env.')
    if not MPESA_CALLBACK_BASE.startswith('https://'):
        raise ImproperlyConfigured('Safaricom only sends results to https. Set SITE_URL or MPESA_CALLBACK_BASE in .env to an https address.')

# Errors go to the log of the container, also when DEBUG is off
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'line': {'format': '{asctime} {levelname} {name}: {message}', 'style': '{'}},
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'line'},
        'alert': {'class': 'insights.watch.AlertHandler'}},
    'root': {'handlers': ['console', 'alert'], 'level': 'INFO'},
    'loggers': {'django': {'handlers': ['console', 'alert'], 'level': 'INFO', 'propagate': False}},
}
