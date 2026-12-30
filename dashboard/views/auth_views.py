from django.conf import settings
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.models import User
from django.contrib.auth.views import PasswordResetConfirmView, PasswordResetView
from django.urls import reverse_lazy
from django.utils.translation import gettext as _

from ..forms import FarmerSignupForm
from ..services import login_throttle, password_reset


def _home_for(user):
    """Farmers land in their own space; everyone else on the dashboard."""
    profile = getattr(user, 'profile', None)
    if profile is not None and profile.role == 'farmer' and not user.is_superuser:
        return 'dashboard:farmer_home'
    return 'dashboard:dashboard'


def landing_view(request):
    """Show the home page with project description — no redirect for authenticated users."""
    if request.user.is_authenticated:
        return redirect(_home_for(request.user))
    return render(request, 'dashboard/home.html')


def login_view(request):
    """Display login page and handle authentication."""
    if request.user.is_authenticated:
        next_url = request.GET.get('next') or request.POST.get('next') or _home_for(request.user)
        if not next_url.startswith('/') or '//' in next_url:
            next_url = _home_for(request.user)
        return redirect(next_url)

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        if login_throttle.blocked(username):
            messages.error(request, _('Too many failed sign-ins. Try again in 15 minutes.'))
            return render(request, 'dashboard/login.html', status=429)
        # Check if the account exists but is inactive (pending confirmation)
        # before calling authenticate(), because Django's ModelBackend returns
        # None for is_active=False users and we'd lose the specific message.
        # Only said to someone who knows the password: otherwise it would
        # tell anyone which usernames exist.
        user_qs = User.objects.filter(username__iexact=username).first()
        if user_qs is not None and not user_qs.is_active and user_qs.check_password(password):
            messages.error(
                request,
                _('Your account is not yet confirmed. Please wait for an administrator to approve it before signing in.')
            )
            return render(request, 'dashboard/login.html')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login_throttle.succeeded(username)
            auth_login(request, user)
            next_url = request.POST.get('next') or request.GET.get('next') or _home_for(user)
            if not next_url.startswith('/') or '//' in next_url:
                next_url = _home_for(user)
            return redirect(next_url)
        login_throttle.failed(username)
        # One message whether or not the username exists (no account probing).
        messages.error(request, _('Invalid username or password.'))

    return render(request, 'dashboard/login.html')


def signup_view(request):
    """Public farmer self-registration.

    Collects username, optional email, phone number, password and confirm
    password. The account is active immediately; the farmer is sent to the
    login page to sign in.
    """
    if request.user.is_authenticated:
        return redirect(_home_for(request.user))

    if not settings.ALLOW_SIGNUP:
        messages.info(request, _('Sign-up is closed. Please contact the administrator to get an account.'))
        return redirect('dashboard:login')

    if request.method == 'POST':
        form = FarmerSignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(
                request,
                _('Account created for "{username}". You can now sign in.').format(username=user.username)
            )
            return redirect('dashboard:login')
    else:
        form = FarmerSignupForm()

    return render(request, 'dashboard/signup.html', {'form': form})


def logout_view(request):
    """Log out current user and redirect to login."""
    auth_logout(request)
    messages.info(request, _('You have been logged out.'))
    return redirect('dashboard:login')


class ResetRequestView(PasswordResetView):
    """Ask for a reset link. The answer never says whether the account exists."""
    template_name = 'dashboard/password_reset.html'
    form_class = password_reset.ResetRequestForm
    email_template_name = 'dashboard/email/password_reset.txt'
    subject_template_name = 'dashboard/email/password_reset_subject.txt'
    success_url = reverse_lazy('dashboard:password_reset_sent')
    extra_context = {'step': 'request'}

    def dispatch(self, request, *args, **kwargs):
        if not settings.PASSWORD_RESET_ENABLED:
            messages.info(request, _('Password reset by email is not available. Contact your platform administrator.'))
            return redirect('dashboard:login')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        if not password_reset.allowed(form.cleaned_data['email']):
            return redirect(self.success_url)
        # The proxy in front (ngrok, Render) speaks https, but this server may
        # only see http; the link must still be https.
        host = self.request.get_host().rsplit(':', 1)[0]
        form.save(
            request=self.request,
            use_https=self.request.is_secure() or not (settings.DEBUG or host in ('localhost', '127.0.0.1')),
            from_email=self.from_email,
            email_template_name=self.email_template_name,
            subject_template_name=self.subject_template_name,
            token_generator=self.token_generator,
        )
        return redirect(self.success_url)


def password_reset_sent_view(request):
    return render(request, 'dashboard/password_reset.html', {'step': 'sent'})


class ResetConfirmView(PasswordResetConfirmView):
    """Choose the new password from the emailed link."""
    template_name = 'dashboard/password_reset.html'
    success_url = reverse_lazy('dashboard:login')
    extra_context = {'step': 'confirm'}

    def form_valid(self, form):
        from rest_framework.authtoken.models import Token
        response = super().form_valid(form)
        # Browser sessions end by themselves when the password changes; the
        # phone app's token does not.
        Token.objects.filter(user=self.user).delete()
        login_throttle.succeeded(self.user.get_username())
        messages.success(self.request, _('Your password has been changed. You can now sign in.'))
        return response
