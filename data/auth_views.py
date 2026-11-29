"""Logging in on the website, so staff can edit and delete items there.

The site logs in with a Django account (the same one as the admin) and gets a
session cookie: HTTP-only, HTTPS-only, SameSite=Lax, 8 hours (settings_prod.py).
Only staff accounts may log in here, since editing needs staff anyway (see
data/permissions.py). nginx limits how often /api/auth/login/ can be tried.

The CSRF cookie is HTTP-only on the live site, so the page can't read it. /me
hands the page the token to send back in X-CSRFToken instead.
"""
from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.utils.decorators import method_decorator
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


def _who(request):
    user = request.user
    signed_in = bool(user and user.is_authenticated)
    return {
        'authenticated': signed_in,
        'username': user.username if signed_in else None,
        'is_staff': bool(signed_in and user.is_staff),
        'csrf': get_token(request),
    }


@method_decorator(ensure_csrf_cookie, name='dispatch')
class Me(APIView):
    """Who's logged in on this browser, and the CSRF token for changes."""
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(_who(request))


# DRF skips Django's CSRF check for anyone not logged in, so login and logout ask for it
# themselves. Without it a page elsewhere could log a visitor in or out of 3kpi
@method_decorator(csrf_protect, name='dispatch')
class Login(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        username = str(request.data.get('username', ''))[:150]
        password = str(request.data.get('password', ''))
        user = authenticate(request, username=username, password=password)
        # The same answer for a wrong name, a wrong password and a non-staff account,
        # so it doesn't tell anyone which names exist
        if user is None or not user.is_staff or not user.is_active:
            return Response({'detail': 'Wrong username or password.'}, status=status.HTTP_400_BAD_REQUEST)
        login(request, user)
        return Response(_who(request))


@method_decorator(csrf_protect, name='dispatch')
class Logout(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        logout(request)
        return Response(_who(request))
