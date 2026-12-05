"""Public demo access is available only under the isolated demo settings."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpResponseForbidden, HttpResponseNotFound, HttpResponse


# Public-facing entry screens stay reachable in demo mode (unauthenticated GET)
# so visitors can inspect the Sign-in, Sign-up (including its Demo option), and
# public admission screens without being redirected away to the dashboard.
DEMO_UNAUTHENTICATED_PREFIXES = ('/login/', '/signup/', '/admission/apply/', '/admission/status/')


class DemoMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not getattr(settings, 'DEMO_MODE', False):
            return self.get_response(request)
        # No admin or account management, and no writes through forms or APIs.
        if request.path_info.startswith('/admin/'):
            return HttpResponseNotFound()
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            return HttpResponseForbidden('ডেমো শুধু দেখার জন্য। তথ্য পরিবর্তন করা যাবে না।')
        if request.path_info.startswith(DEMO_UNAUTHENTICATED_PREFIXES):
            return self.get_response(request)
        user = get_user_model().objects.filter(username='demo', is_superuser=True, is_active=True).first()
        if user is None:
            return HttpResponse('Demo is not ready. Run seed_demo.', status=503)
        # Request-local identity only: no public password or privileged session.
        request.user = user
        return self.get_response(request)

