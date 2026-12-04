import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
ASSESSMENT_QUESTION_MODEL = "gemini-3.5-flash-lite"

DEBUG = os.environ.get("DJANGO_DEBUG") == "1"
LOCAL_ASSESSMENT_HISTORY = os.environ.get("DJANGO_LOCAL_ASSESSMENT_HISTORY", "1") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if DEBUG and not SECRET_KEY:
    SECRET_KEY = "django-insecure-portfolio-local-dev"

ALLOWED_HOSTS = os.environ.get(
    "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend"
).split(",")

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
INSTALLED_APPS = ["assessments"]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("DJANGO_DB_PATH", BASE_DIR / "db.sqlite3"),
    },
}

MARKET_DATA_CACHE = Path(os.environ.get(
    "DJANGO_MARKET_DATA_CACHE", Path(DATABASES["default"]["NAME"]).with_name("market-data.json")
))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
