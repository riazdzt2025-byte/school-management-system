"""Gate duty: daily discipline notes (hair, nails, belt, lateness, uniform).

The gate teacher works on a phone at the school entrance, so the entry screen is
built for speed:

1. Type a roll number. Every active student with that roll is listed, across
   all classes and sections (roll 5 in class 6 and roll 5 in class 9 both show).
2. Tap a student. Today's input form appears first, then this month's record
   for that student. Earlier months are one tap away.

Each discipline item is a three-way choice: OK / problem / not checked. "Not
checked" is stored as NULL so an item the teacher did not look at is never
counted as a failure.

Reports (weekly, monthly, yearly) roll the same rows up per student for the
whole institution or one class.
"""
from __future__ import annotations

import calendar
import datetime as dt

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import GateDutyRecord, Student
from .result_utils import class_filter_variants
from .views import _filter_by_selected_institution

#: (field, Bengali label). ``True`` = OK, ``False`` = problem, ``None`` = not checked.
ITEMS = [
    ('hair_cut', 'চুল কাটা'),
    ('nails_cut', 'নখ কাটা'),
    ('belt', 'বেল্ট'),
    ('on_time', 'সময়মতো (লেট নয়)'),
    ('uniform_ok', 'পোশাক ঠিক আছে'),
]
ITEM_FIELDS = [field for field, _label in ITEMS]

_BENGALI_DIGITS = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')


def _normalise_digits(text):
    return (text or '').translate(_BENGALI_DIGITS).strip()


def _tri_state(raw):
    """Form value -> stored value: '1' OK, '0' problem, '' not checked."""
    if raw == '1':
        return True
    if raw == '0':
        return False
    return None


def _month_bounds(year, month):
    last_day = calendar.monthrange(year, month)[1]
    return dt.date(year, month, 1), dt.date(year, month, last_day)


def _parse_month(text, fallback):
    try:
        year, month = (int(part) for part in text.split('-'))
        if 1 <= month <= 12:
            return year, month
    except (AttributeError, ValueError):
        pass
    return fallback.year, fallback.month


def _shift_month(year, month, delta):
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def _cell(value):
    """Stored value -> template state: 'ok', 'bad' or 'none'."""
    if value is True:
        return 'ok'
    if value is False:
        return 'bad'
    return 'none'


def _summary(records):
    """Count problems per item and notes over an iterable of records."""
    counts = {field: 0 for field in ITEM_FIELDS}
    notes = 0
    days = 0
    for record in records:
        days += 1
        for field in ITEM_FIELDS:
            if getattr(record, field) is False:
                counts[field] += 1
        if record.note:
            notes += 1
    return {'days': days, 'problems': counts, 'total_problems': sum(counts.values()), 'notes': notes}


def _scoped_students(request):
    return _filter_by_selected_institution(
        request, Student.objects.filter(is_archived=False, status='ACTIVE'),
    ).select_related('institution')


@login_required
@permission_required('students.view_student', raise_exception=True)
@require_http_methods(['GET', 'POST'])
def gate_duty_entry(request):
    today = timezone.localdate()
    students = _scoped_students(request)

    roll = _normalise_digits(request.GET.get('roll') or request.POST.get('roll'))
    student_pk = (request.GET.get('student') or request.POST.get('student') or '').strip()
    year, month = _parse_month(request.GET.get('month'), today)

    # Step 1 — every student with this roll number, all classes and sections.
    matches = []
    if roll.isdigit():
        matches = list(
            students.filter(roll_no=int(roll))
            .order_by('admission_class', 'section', 'name')
        )

    student = None
    if student_pk.isdigit():
        student = students.filter(pk=int(student_pk)).first()

    if request.method == 'POST' and student is not None:
        entry_date = today
        raw_date = (request.POST.get('date') or '').strip()
        if raw_date:
            try:
                entry_date = dt.date.fromisoformat(raw_date)
            except ValueError:
                messages.error(request, 'তারিখ সঠিক নয়।')
                entry_date = None
        if entry_date is not None and entry_date > today:
            messages.error(request, 'ভবিষ্যতের তারিখে গেইট ডিউটি লেখা যাবে না।')
        elif entry_date is not None and student.institution_id is None:
            messages.error(request, 'শিক्षার্থীর প্রতিষ্ঠান নির্ধারিত নেই।')
        elif entry_date is not None:
            values = {field: _tri_state(request.POST.get(field, '')) for field in ITEM_FIELDS}
            note = (request.POST.get('note') or '').strip()[:255]
            if all(value is None for value in values.values()) and not note:
                messages.info(request, 'কোনো তথ্য লেখা হয়নি।')
            else:
                GateDutyRecord.objects.update_or_create(
                    institution=student.institution,
                    student=student,
                    date=entry_date,
                    defaults={**values, 'note': note, 'created_by': request.user},
                )
                messages.success(request, f'{student.name} — {entry_date:%d/%m/%Y} এর গেইট ডিউটি সেভ হয়েছে।')
        base = reverse('gate_duty_entry')
        return redirect(f'{base}?student={student.pk}&roll={roll}&month={year:04d}-{month:02d}')

    context = {
        'roll': roll,
        'matches': matches,
        'student': student,
        'items': ITEMS,
        'today': today,
        'month_value': f'{year:04d}-{month:02d}',
        'month_label': dt.date(year, month, 1),
    }

    if student is not None:
        # Today's entry, pre-filled if already saved.
        todays = GateDutyRecord.objects.filter(student=student, date=today).first()
        context['todays'] = todays
        context['today_note'] = todays.note if todays else ''
        context['item_rows'] = [
            {
                'field': field,
                'label': label,
                'state': _cell(getattr(todays, field)) if todays else 'none',
            }
            for field, label in ITEMS
        ]

        first, last = _month_bounds(year, month)
        records = list(
            GateDutyRecord.objects.filter(student=student, date__range=(first, last))
            .order_by('-date')
        )
        context['records'] = [
            {
                'date': record.date,
                'note': record.note,
                'cells': [_cell(getattr(record, field)) for field in ITEM_FIELDS],
            }
            for record in records
        ]
        context['month_summary'] = _summary(records)
        context['items_summary'] = [
            (label, context['month_summary']['problems'][field]) for field, label in ITEMS
        ]

        # Previous and next month links, plus the last six months at a glance.
        prev_y, prev_m = _shift_month(year, month, -1)
        next_y, next_m = _shift_month(year, month, 1)
        context['prev_month'] = f'{prev_y:04d}-{prev_m:02d}'
        context['next_month'] = f'{next_y:04d}-{next_m:02d}'
        history = []
        for delta in range(0, 6):
            hy, hm = _shift_month(year, month, -delta)
            hf, hl = _month_bounds(hy, hm)
            hist_records = GateDutyRecord.objects.filter(
                student=student, date__range=(hf, hl),
            ).only(*ITEM_FIELDS, 'note')
            summary = _summary(hist_records)
            history.append({
                'value': f'{hy:04d}-{hm:02d}',
                'label': dt.date(hy, hm, 1),
                'days': summary['days'],
                'problems': summary['total_problems'],
            })
        context['history'] = history

    return render(request, 'students/gate_duty.html', context)


@login_required
@permission_required('students.view_student', raise_exception=True)
def gate_duty_report(request):
    """Weekly, monthly or yearly gate-duty roll-up per student."""
    today = timezone.localdate()
    period = request.GET.get('period') or 'month'
    if period not in ('week', 'month', 'year'):
        period = 'month'
    try:
        anchor = dt.date.fromisoformat(request.GET.get('date') or '')
    except ValueError:
        anchor = today
    if anchor > today:
        anchor = today

    if period == 'week':
        # School week starts on Saturday (Python weekday: Mon=0 ... Sat=5).
        start = anchor - dt.timedelta(days=(anchor.weekday() - 5) % 7)
        end = start + dt.timedelta(days=6)
        label = f'{start:%d/%m/%Y} – {end:%d/%m/%Y}'
    elif period == 'year':
        start, end = dt.date(anchor.year, 1, 1), dt.date(anchor.year, 12, 31)
        label = str(anchor.year)
    else:
        start, end = _month_bounds(anchor.year, anchor.month)
        label = f'{anchor:%B %Y}'

    class_name = (request.GET.get('admission_class') or '').strip()
    records = GateDutyRecord.objects.filter(
        institution__in=_scoped_students(request).values('institution'),
        date__range=(start, end),
    )
    if class_name:
        records = records.filter(student__admission_class__in=class_filter_variants(class_name))

    rows = (
        records.values('student_id', 'student__name', 'student__admission_class',
                       'student__section', 'student__roll_no')
        .annotate(
            days=Count('id'),
            hair_bad=Count('id', filter=Q(hair_cut=False)),
            nails_bad=Count('id', filter=Q(nails_cut=False)),
            belt_bad=Count('id', filter=Q(belt=False)),
            late=Count('id', filter=Q(on_time=False)),
            uniform_bad=Count('id', filter=Q(uniform_ok=False)),
            notes=Count('id', filter=~Q(note='')),
        )
        .order_by('-late', 'student__name')
    )
    rows = list(rows)
    for row in rows:
        row['total'] = row['hair_bad'] + row['nails_bad'] + row['belt_bad'] + row['late'] + row['uniform_bad']

    if period == 'week':
        prev_anchor, next_anchor = start - dt.timedelta(days=7), start + dt.timedelta(days=7)
    elif period == 'year':
        prev_anchor, next_anchor = dt.date(anchor.year - 1, 1, 1), dt.date(anchor.year + 1, 1, 1)
    else:
        py, pm = _shift_month(anchor.year, anchor.month, -1)
        ny, nm = _shift_month(anchor.year, anchor.month, 1)
        prev_anchor, next_anchor = dt.date(py, pm, 1), dt.date(ny, nm, 1)

    return render(request, 'students/gate_duty_report.html', {
        'period': period,
        'label': label,
        'rows': rows,
        'class_name': class_name,
        'prev_date': prev_anchor.isoformat(),
        'next_date': next_anchor.isoformat() if next_anchor <= today else '',
        'anchor': anchor.isoformat(),
        'totals': {
            key: sum(row[key] for row in rows)
            for key in ('days', 'hair_bad', 'nails_bad', 'belt_bad', 'late', 'uniform_bad', 'notes', 'total')
        },
    })
