from django.conf import settings
from django.db.utils import OperationalError, ProgrammingError


def _branding():
    """Developer name and copyright holder; settings values if the table is not ready."""
    from .models import SiteBranding
    try:
        return SiteBranding.current()
    except (OperationalError, ProgrammingError):
        return settings.DEVELOPER_NAME, settings.COPYRIGHT_HOLDER


def school_info(request):
    """Global school branding plus department-aware navigation flags."""
    user = getattr(request, 'user', None)
    can_result_analysis = False
    if user is not None and user.is_authenticated:
        if user.is_superuser or user.is_staff:
            can_result_analysis = True
        else:
            from .models import InstitutionAccess
            active = InstitutionAccess.objects.filter(user=user, is_active=True)
            if active.exists():
                can_result_analysis = active.filter(department__in=['Office', 'Exam']).exists()
            else:
                can_result_analysis = user.groups.filter(
                    name__in=['Office', 'Admission', 'Exam']
                ).exists() or (
                    not user.groups.filter(name='Accounts').exists()
                    and (user.has_perm('students.view_student') or
                         user.has_perm('students.add_exammark'))
                )
    pending_signup_count = 0
    if user is not None and user.is_authenticated and (user.is_superuser or user.is_staff):
        from .models import SignupRequest
        pending_signup_count = SignupRequest.objects.filter(status='PENDING').count()
    developer_name, copyright_holder = _branding()
    offline_available = bool(getattr(settings, 'OFFLINE_SHELL_ENABLED', False))
    return {
        'demo_mode': getattr(settings, 'DEMO_MODE', False),
        'demo_url': getattr(settings, 'DEMO_URL', ''),
        'pending_signup_count': pending_signup_count,
        'SCHOOL_INFO': settings.SCHOOL_INFO,
        'DEVELOPER_NAME': developer_name,
        'COPYRIGHT_HOLDER': copyright_holder,
        'can_result_analysis': can_result_analysis,
        # Offline shell (service worker): only fetched by the browser when the
        # deployment switched it on — see docs/OFFLINE_LOCAL_SERVER_BN.md.
        'offline_available': offline_available,
        'offline_shell_url': getattr(settings, 'OFFLINE_SHELL_URL', '/offline/'),
    }