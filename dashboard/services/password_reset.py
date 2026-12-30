"""Password reset by email: limits, and sending without revealing accounts.

The page answers the same way whether or not an account has the address. The
message is sent from a background thread so the response time does not give it
away either, and a mail server problem is logged instead of shown.
"""
import hashlib
import logging
import threading

from django.contrib.auth.forms import PasswordResetForm
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives
from django.template import loader

logger = logging.getLogger(__name__)

WINDOW_S = 60 * 60
MAX_PER_ADDRESS = 3
MAX_TOTAL = 40
# Address older installs gave the first admin account. Nobody here owns it, so a
# reset link must never go there.
PLACEHOLDER_ADDRESSES = {'admin@abcdry.com'}


def _count(key):
    if cache.add(key, 1, WINDOW_S):
        return 1
    try:
        return cache.incr(key)
    except ValueError:            # expired between add() and incr()
        cache.set(key, 1, WINDOW_S)
        return 1


def allowed(email):
    """At most a few messages per address, and a ceiling for the whole site."""
    digest = hashlib.sha256(email.strip().lower().encode('utf-8', 'replace')).hexdigest()[:40]
    return (_count('pwreset:' + digest) <= MAX_PER_ADDRESS
            and _count('pwreset-total') <= MAX_TOTAL)


def _send(message):
    try:
        message.send()
    except Exception:             # SMTP refused, no network, wrong password...
        logger.exception('Password reset email could not be sent')


def in_background(func, *args):
    threading.Thread(target=func, args=args, daemon=True).start()


class ResetRequestForm(PasswordResetForm):
    def get_users(self, email):
        if email.strip().lower() in PLACEHOLDER_ADDRESSES:
            return []
        return super().get_users(email)

    def send_mail(self, subject_template_name, email_template_name, context,
                  from_email, to_email, html_email_template_name=None):
        subject = ''.join(loader.render_to_string(subject_template_name, context).splitlines())
        body = loader.render_to_string(email_template_name, context)
        in_background(_send, EmailMultiAlternatives(subject, body, from_email, [to_email]))
