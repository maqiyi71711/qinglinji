"""Settings for running the A module locally alongside the project."""
from config.settings import *  # noqa: F403

ROOT_URLCONF = "accounts.local_urls"
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
LOGIN_URL = "accounts:login"
