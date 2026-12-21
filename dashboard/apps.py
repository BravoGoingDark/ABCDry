import logging
import os
from django.apps import AppConfig
from django.db.models.signals import post_migrate

logger = logging.getLogger(__name__)


def create_default_superuser(sender, **kwargs):
    from django.conf import settings
    from django.contrib.auth.models import User
    if User.objects.filter(is_superuser=True).exists():
        return
    username = os.getenv('DJANGO_SUPERUSER_USERNAME', 'admin')
    email = os.getenv('DJANGO_SUPERUSER_EMAIL', 'admin@abcdry.com')
    password = os.getenv('DJANGO_SUPERUSER_PASSWORD')
    # The built-in fallback password is public (it is in this file), so it is
    # only used for local development. Anywhere else, without
    # DJANGO_SUPERUSER_PASSWORD, the account gets an unusable password
    # (render.yaml generates one, so Render is not affected).
    if not password and settings.DEBUG:
        password = 'admin123'
    User.objects.create_superuser(username=username, email=email, password=password or None)
    if not password:
        logger.warning('Created superuser %r without a usable password: set DJANGO_SUPERUSER_PASSWORD '
                       'or run "manage.py changepassword %s".', username, username)


class DashboardConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'dashboard'

    def ready(self):
        post_migrate.connect(create_default_superuser, sender=self)
