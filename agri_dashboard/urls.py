"""
URL configuration for agri_dashboard project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.http import JsonResponse
from django.shortcuts import redirect
from django.templatetags.static import static
from django.urls import include, path
from django.views.defaults import page_not_found, server_error
from django.views.i18n import set_language

from agri_dashboard.middleware import LoginRequiredMiddleware


def not_found(request, exception=None):
    """404 in JSON on API paths (the mobile app parses every API answer as
    JSON; a malformed id such as /farmer/api/farms/%20/ matches no route)."""
    if request.path.startswith(LoginRequiredMiddleware.API_PREFIXES):
        return JsonResponse({'error': 'Not found.'}, status=404)
    return page_not_found(request, exception)


def server_failed(request):
    """500 in JSON on API paths (seen while the database was down: the app got
    an HTML error page it could not parse)."""
    if request.path.startswith(LoginRequiredMiddleware.API_PREFIXES):
        return JsonResponse({'error': 'Server error. Try again in a moment.'}, status=500)
    return server_error(request)


def favicon(request):
    """Tab icon for pages without our <head> (Django admin, error pages)."""
    return redirect(static('dashboard/pwa/favicon-32.png'))


handler404 = not_found
handler500 = server_failed

urlpatterns = [
    path('favicon.ico', favicon, name='favicon'),
    path('admin/', admin.site.urls),
    path('i18n/setlang/', set_language, name='set_language'),
    path('', include('dashboard.urls')),
]
