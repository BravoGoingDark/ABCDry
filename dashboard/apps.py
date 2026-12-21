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


def seed_reference_data(sender, **kwargs):
    """On Render only: load data/render_seed.json.gz after every migrate, so the
    site shows the same reference data as the developer's machine. Idempotent."""
    if not os.getenv('RENDER'):
        return
    try:
        from .management.commands.seed_render_data import run
        logger.info('seed_render_data: %s', run())
    except Exception:                                   # never block a deploy
        logger.exception('seed_render_data failed')


class DashboardConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'dashboard'

    def ready(self):
        post_migrate.connect(create_default_superuser, sender=self)
        post_migrate.connect(seed_reference_data, sender=self)
