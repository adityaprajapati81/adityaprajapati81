"""
Settings for the Work Scheduler backend.

The values you will most likely change are at the top:
  - DATABASES   → the PostgreSQL database name, user and password
  - MEDIA_ROOT  → the folder where uploaded videos are saved

Each value can also be set with an environment variable of the same name
(for example DB_PASSWORD), so you don't have to change this file on the server.
"""

import os
from pathlib import Path

# The "work-scheduler-backend" folder
BASE_DIR = Path(__file__).resolve().parent.parent


# ---------- Security ----------

# Keep this secret on a real server: set the SECRET_KEY environment variable there.
SECRET_KEY = os.environ.get(
    "SECRET_KEY",
    "django-insecure-change-me-on-the-real-server-7x6+cv5u&l1s1iq==mg4182",
)

# True while developing (shows detailed error pages). Set DEBUG=False on the real server.
DEBUG = os.environ.get("DEBUG", "True") == "True"

# The web addresses this backend may be opened from. On the real server:
# ALLOWED_HOSTS=api.kraftcone.in
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# The websites that may use this backend from the browser (see config/cors.py).
# On the real server: CORS_ALLOWED_ORIGINS=https://kraftcone.in,https://www.kraftcone.in
CORS_ALLOWED_ORIGINS = os.environ.get(
    "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",")

# The PHP part of the website keeps the LOGINS and Create Account. Django asks it who is
# logged in (see config/php_auth.py). On the real server: PHP_API_URL=https://kraftcone.in/api
PHP_API_URL = os.environ.get("PHP_API_URL", "http://127.0.0.1:8000/api")

# Needed for logging in to the Django admin page over https on the real server.
# On the real server: CSRF_TRUSTED_ORIGINS=https://api.kraftcone.in
CSRF_TRUSTED_ORIGINS = [
    origin for origin in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if origin
]

# On the real server, Nginx receives the https request and passes it on to Django.
# This tells Django that the original request was https.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

if not DEBUG:
    # Extra safety on the real server (https only cookies)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True


# ---------- Apps ----------
# Django's own apps first, then ours (one app per part of the work flow).

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Our apps
    "clients",        # Step 1: client businesses
    "plans",          # Step 2-3: plans and the client's review
    "scheduling",     # Step 4: shoot bookings
    "teams",          # Step 5: shoot teams and raw data
    "editing",        # Step 7-9: editors, edit jobs and the client's video review
    "notifications",  # admin notifications
    "uploads",        # uploaded files (raw and edited videos)
    "shootdata",      # the shoot data a client sends from "My Projects" (Shoot Completed)
]

MIDDLEWARE = [
    "config.cors.CorsMiddleware",  # lets the Kraftcone website call this backend (see config/cors.py)
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "config.json_errors.JsonErrorsMiddleware",  # errors in /api/ are sent as JSON (with the reason)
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


# ---------- Database (PostgreSQL) ----------
# Create the database once (see README.md), then put its details here.

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DB_NAME", "work_scheduler"),
        "USER": os.environ.get("DB_USER", "scheduler"),
        "PASSWORD": os.environ.get("DB_PASSWORD", "scheduler"),
        "HOST": os.environ.get("DB_HOST", "localhost"),
        "PORT": os.environ.get("DB_PORT", "5432"),
    }
}


# ---------- Password rules (used by the Django admin login) ----------

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ---------- Language and time ----------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"  # "today" for bookings is checked in Indian time
USE_I18N = True
USE_TZ = True


# ---------- Files ----------

STATIC_URL = "static/"
# On the real server, "python manage.py collectstatic" copies the Django admin's
# styles here, and Nginx serves them (see deploy/nginx-api.conf)
STATIC_ROOT = BASE_DIR / "staticfiles"

# Uploaded videos are saved in this folder (work-scheduler-backend/media/), NOT in the database.
# The database only keeps each file's name, size and path.
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Uploads bigger than 5 MB are written to a temporary file while they arrive,
# so large videos don't fill the server's memory.
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
# A whole FOLDER can be uploaded (raw data or edited video): it comes as many files
# (Django's default allows only 100 in one upload)
DATA_UPLOAD_MAX_NUMBER_FILES = 2000

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
