"""One-page marks entry: every subject of an exam in one full-mark-sheet grid.

The existing ``enter_marks`` page asks the teacher to pick one subject, enter
its marks, save, and come back for the next subject. This page shows the whole
class as a mark sheet instead: one row per student (roll order), one column per
subject, and every box editable before a single Save.

Scope and rules
---------------
* Only subjects that are plain totals are shown as editable columns. A subject
  split into parts (CQ / MCQ / Practical ...) needs one box per part, so it stays
  on its own ``enter_marks`` page; it appears here as a locked column with a link.
* Exactly the same guards as ``enter_marks``: the exam's institution, the
  published-result lock, a teacher may only fill the papers and sections they
  are assigned, religion papers follow each student's religion, and a blank box
  means "not sat" (stored as no row), never zero.
* Saving reuses the same validation (0..full marks, at most 2 decimals) and the
  same bounded bulk upsert as the single-subject page.
"""
from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .models import MARK_PARTS, Exam, ExamMark
from .result_utils import (
    class_filter_variants,
    get_exam_group_choices,
    get_exam_students,
    get_exam_subjects,
    get_student_subject_ids,
    get_subject_marks,
    parse_mark_text,
    religion_paper_for,
    religion_subject_map,
)
from .teacher_scope import teacher_assignments, teacher_employee, teacher_students
from .views import (
    _bulk_upsert_exam_marks,
    _get_scoped_object_or_404,
    _reject_locked_marks_write,
    _unlock_published_marks,
    published_marks_lock_state,
)


def _cell_key(student_pk, subject_pk):
    return f'mark_{student_pk}_{subject_pk}'


@login_required
@permission_required('students.add_exammark', raise_exception=True)
@require_http_methods(['GET', 'POST'])
def marks_grid_entry(request, pk):
    exam = _get_scoped_object_or_404(request, Exam, pk, lambda e: e.institution)
    is_teacher = request.session.get('selected_department') == 'Teacher'
    teacher = teacher_employee(request.user) if is_teacher else None
    if is_teacher and teacher is None:
        messages.error(request, 'Your account is not linked to a teacher record.')
        return redirect('teacher_home')

    group_choices = get_exam_group_choices(exam)
    valid_group_codes = {code for code, _label in group_choices}
    selected_group = ''
    if not exam.group:
        requested = (request.POST.get('group') or request.GET.get('group') or '').strip()
        if requested in valid_group_codes:
            selected_group = requested

    students = list(get_exam_students(exam, group=selected_group or None))
    if is_teacher:
        allowed_students = set(teacher_students(teacher).values_list('pk', flat=True))
        students = [student for student in students if student.pk in allowed_students]

    all_subjects, _filtered = get_exam_subjects(exam, group=selected_group or None)
    student_subject_ids = get_student_subject_ids(
        exam, students, subjects=all_subjects, group=selected_group or None,
    )
    religion_by_pk = religion_subject_map(exam, all_subjects)

    used_ids = set()
    for assigned in student_subject_ids.values():
        used_ids.update(assigned)
    subjects = [item for item in all_subjects if item.pk in used_ids]
    applicable_religion = {
        religion_paper_for(student, religion_by_pk) for student in students
    }
    subjects = [
        item for item in subjects
        if item.pk not in religion_by_pk or item.pk in applicable_religion
    ]

    if is_teacher:
        assignments = list(teacher_assignments(teacher))
        taught = {
            assignment.subject_id for assignment in assignments
            if exam.admission_class in class_filter_variants(assignment.admission_class)
        }
        subjects = [item for item in subjects if item.pk in taught]

    # Split subjects (parts) cannot be a single box; they link to their own page.
    columns = []
    for subject in subjects:
        config = get_subject_marks(exam, subject, group=selected_group or None)
        columns.append({
            'subject': subject,
            'config': config,
            'split': bool(config.parts),
            'full_marks': config.full_marks,
            'pass_marks': config.pass_marks,
        })

    editable = [column for column in columns if not column['split']]
    published_lock = published_marks_lock_state(request, exam)

    def sits(student, subject):
        if subject.pk in religion_by_pk:
            return (
                religion_paper_for(student, religion_by_pk) == subject.pk
                and subject.pk in student_subject_ids.get(student.pk, set())
            )
        return subject.pk in student_subject_ids.get(student.pk, set())

    grid_url = reverse('marks_grid_entry', kwargs={'pk': exam.pk})
    if selected_group:
        grid_url += f'?group={selected_group}'

    if request.method == 'POST':
        if published_lock['locked']:
            if request.POST.get('unlock_published_marks'):
                _unlock_published_marks(request, exam, view='marks_grid_entry')
                messages.success(request, 'Published marks unlocked for this exam.')
            else:
                _reject_locked_marks_write(request, exam, view='marks_grid_entry')
            return redirect(grid_url)

        pending = []
        skipped = []
        for column in editable:
            subject = column['subject']
            for student in students:
                if not sits(student, subject):
                    continue
                raw = (request.POST.get(_cell_key(student.pk, subject.pk)) or '').strip()
                if raw == '':
                    continue
                value = parse_mark_text(raw)
                if value is None:
                    skipped.append(f'{subject.name}: {student.name} — not a number')
                    continue
                if value.as_tuple().exponent < -2:
                    skipped.append(f'{subject.name}: {student.name} — at most 2 decimal places')
                    continue
                if value < 0 or value > column['full_marks']:
                    skipped.append(
                        f'{subject.name}: {student.name} — must be 0 to {column["full_marks"]}'
                    )
                    continue
                pending.append(ExamMark(
                    exam_id=exam.pk,
                    student_id=student.pk,
                    subject_id=subject.pk,
                    marks_obtained=value,
                    **{ExamMark.obtained_field(part['key']): None for part in MARK_PARTS},
                ))

        if pending:
            update_fields = ['marks_obtained'] + [
                ExamMark.obtained_field(part['key']) for part in MARK_PARTS
            ]
            _bulk_upsert_exam_marks(pending, update_fields)
        for text in skipped[:5]:
            messages.error(request, f'Not saved: {text}.')
        if len(skipped) > 5:
            messages.error(request, f'{len(skipped) - 5} further invalid mark(s) were skipped.')
        if pending:
            messages.success(request, f'{len(pending)} mark(s) saved.')
        elif not skipped:
            messages.info(request, 'No marks entered.')
        return redirect(grid_url)

    existing = {
        (mark.student_id, mark.subject_id): mark
        for mark in ExamMark.objects.filter(exam=exam, subject__in=[c['subject'] for c in editable])
    }
    rows = []
    for student in students:
        cells = []
        for column in columns:
            subject = column['subject']
            if column['split']:
                cells.append({'split': True, 'subject': subject})
                continue
            mark = existing.get((student.pk, subject.pk))
            cells.append({
                'split': False,
                'subject': subject,
                'key': _cell_key(student.pk, subject.pk),
                'value': '' if mark is None else mark.marks_obtained,
                'sits': sits(student, subject),
            })
        rows.append({'student': student, 'cells': cells})

    return render(request, 'students/marks_grid.html', {
        'exam': exam,
        'columns': columns,
        'rows': rows,
        'group_choices': group_choices,
        'selected_group': selected_group,
        'show_group_picker': not exam.group and bool(group_choices),
        'published_lock': published_lock,
        'grid_url': grid_url,
        'editable_count': len(editable),
    })
