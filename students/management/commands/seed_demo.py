"""Create fictional sample records, only in the dedicated demo database."""
from datetime import date
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from students.models import Institution, Student, MoneyReceipt, Voucher


class Command(BaseCommand):
    help = 'Seed fictional demo data (requires isolated demo settings).'

    @transaction.atomic
    def handle(self, *args, **options):
        if not getattr(settings, 'DEMO_MODE', False):
            raise CommandError('Use school_system.demo_settings, never the production database.')
        user, _ = get_user_model().objects.get_or_create(username='demo', defaults={'is_staff': True, 'is_superuser': True})
        user.is_staff = user.is_superuser = user.is_active = True
        user.set_unusable_password()
        user.save()
        institution, _ = Institution.objects.get_or_create(name='ডেমো স্কুল', defaults={'classes': '6,7,8,9,10', 'number': 1})
        student, _ = Student.objects.get_or_create(student_id='DEMO001', defaults={
            'institution': institution, 'name': 'নমুনা শিক্ষার্থী', 'admission_class': '6',
            'section': 'A', 'roll_no': 1, 'admission_year': 2026, 'guardian_contact_no': '',
        })
        MoneyReceipt.objects.get_or_create(receipt_no='DEMO-001', defaults={
            'student': student, 'purpose': 'নমুনা বেতন', 'amount': 500, 'date': date(2026, 1, 1), 'created_by': user,
        })
        Voucher.objects.get_or_create(purpose='নমুনা খরচ', institution=institution, defaults={
            'amount': 200, 'date': date(2026, 1, 1), 'status': 'PAID', 'created_by': user,
        })
        self.stdout.write(self.style.SUCCESS('Fictional demo data ready.'))
