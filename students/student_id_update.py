"""Give the students of one class new Student IDs, matched by roll number.

The office keeps the official ID list as a sheet of Roll No. / ID No. (and
usually the name). Setting those IDs one by one is not possible even by hand:
an ID on the list is often still held by *another* student of the class,
because the software numbers new students the same way (year + class + serial).

This module reads the sheet, works out exactly what would change and applies
it. Nothing but ``Student.student_id`` is ever written.
"""
import hashlib
import json
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher

import openpyxl
from django.db import transaction
from django.utils import timezone

from .audit import record_audit
from .models import Student, class_label_spellings, normalize_class_label

HEADERS = {
    'roll': ('roll no', 'roll', 'roll number', 'রোল', 'রোল নং'),
    'student_id': ('id no', 'id', 'student id', 'id number', 'student id no',
                   'new id', 'আইডি', 'আইডি নং'),
    'name': ("student's name", 'student name', 'students name', 'name', 'নাম'),
}
HEADER_SEARCH_ROWS = 10
MAX_ROWS = 2000
MAX_ERRORS_SHOWN = 20
ID_RE = re.compile(r'[A-Za-z0-9-]{1,20}')
NAME_MATCH_RATIO = 0.6
# Titles and prefixes that are typed differently from one list to the next.
NAME_NOISE = {'md', 'mohammad', 'mohammed', 'muhammad', 'mst', 'most', 'mosammat', 'miss'}
_BANGLA_DIGITS = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')


class SheetError(ValueError):
    """The sheet cannot be used; ``errors`` says why, line by line."""

    def __init__(self, errors):
        self.errors = errors[:MAX_ERRORS_SHOWN]
        if len(errors) > MAX_ERRORS_SHOWN:
            self.errors.append(f'… and {len(errors) - MAX_ERRORS_SHOWN} more.')
        super().__init__(' '.join(self.errors))


def _text(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return ' '.join(str(value).split()).translate(_BANGLA_DIGITS)


def _header(value):
    return _text(value).lower().replace('’', "'").rstrip('.')


def _find_columns(rows):
    for index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        labels = [_header(cell) for cell in row]
        columns = {
            key: next((labels.index(name) for name in names if name in labels), None)
            for key, names in HEADERS.items()
        }
        if columns['roll'] is not None and columns['student_id'] is not None:
            return index, columns
    raise SheetError(['The sheet needs a heading row with "Roll No." and "ID No." columns.'])


def read_sheet(upload):
    """``[{'roll', 'student_id', 'name'}]`` from an .xlsx file.

    Any bad line rejects the whole sheet: a list that gives one roll two IDs,
    or one ID to two rolls, has to be corrected by the office, not guessed at.
    """
    try:
        sheet = openpyxl.load_workbook(upload, data_only=True, read_only=True).active
        rows = list(sheet.iter_rows(values_only=True, max_row=MAX_ROWS + HEADER_SEARCH_ROWS + 1))
    except Exception as exc:  # openpyxl raises many types for a damaged file
        raise SheetError(['The file could not be read. Save it as .xlsx and try again.']) from exc

    start, columns = _find_columns(rows)
    parsed, errors = [], []
    for number, row in enumerate(rows[start + 1:], start=start + 2):
        def cell(key):
            index = columns[key]
            return _text(row[index]) if index is not None and index < len(row) else ''

        roll, student_id = cell('roll'), cell('student_id')
        if not roll and not student_id:
            continue
        if not roll.isdigit() or int(roll) == 0:
            errors.append(f'Row {number}: "{roll}" is not a roll number.')
        elif not ID_RE.fullmatch(student_id):
            errors.append(
                f'Row {number} (roll {roll}): "{student_id}" is not a valid ID '
                '(English letters, digits and "-", at most 20 characters).'
            )
        else:
            parsed.append({'roll': int(roll), 'student_id': student_id, 'name': cell('name')})

    if len(parsed) > MAX_ROWS:
        errors.append(f'The sheet has more than {MAX_ROWS} rows.')
    for roll, count in Counter(row['roll'] for row in parsed).items():
        if count > 1:
            errors.append(f'Roll {roll} is on the sheet {count} times.')
    for student_id, count in Counter(row['student_id'].upper() for row in parsed).items():
        if count > 1:
            errors.append(f'ID {student_id} is on the sheet {count} times.')
    if not parsed and not errors:
        errors.append('The sheet has no student rows.')
    if errors:
        raise SheetError(errors)
    return parsed


def names_agree(first, second):
    """Loose comparison: spelling, case, word order and titles may differ."""
    def key(name):
        words = [word for word in re.split(r'[\W\d_]+', name.lower()) if word]
        return ''.join(sorted(word for word in words if word not in NAME_NOISE) or words)

    return SequenceMatcher(None, key(first), key(second), autojunk=False).ratio() >= NAME_MATCH_RATIO


def _fresh_ids(students, admission_class, reserved):
    """A new, never-used ID for each student, in the software's own format."""
    code = normalize_class_label(admission_class).zfill(2)
    fresh = {}
    for student in students:
        prefix = f'{student.admission_year or timezone.now().year}{code}'
        serials = [
            int(value[len(prefix):]) for value in reserved
            if value.startswith(prefix) and re.fullmatch(r'[0-9]{3}', value[len(prefix):])
        ]
        # Continue after the last serial; reuse a gap only once 999 is reached.
        serial = max(serials, default=0) + 1
        if serial > 999:
            serial = next((n for n in range(1, 1000) if n not in serials), None)
        if serial is None:
            raise SheetError([f'No free ID is left in the series {prefix}001–{prefix}999.'])
        fresh[student.pk] = f'{prefix}{serial:03d}'
        reserved.add(fresh[student.pk])
    return fresh


def build_plan(institution, admission_class, section, rows, lock=False):
    """What applying ``rows`` would do. Reads only.

    ``changes``    students on the list whose ID will change
    ``unchanged``  how many on the list already have the right ID
    ``displaced``  students of the class who are not on the list but hold an ID
                   that belongs to someone on it; they get a new unused ID
    ``skipped``    list rows that cannot be applied, with the reason
    ``unlisted``   active students of the class the list says nothing about
    """
    everyone = Student.objects.filter(
        institution=institution, admission_class__in=class_label_spellings(
            normalize_class_label(admission_class)),
    ).order_by('roll_no', 'pk')
    if lock:
        everyone = everyone.select_for_update()
    class_students = {student.pk: student for student in everyone}
    by_roll = defaultdict(list)
    for student in class_students.values():
        in_section = not section or student.section.strip().upper() == section.upper()
        if in_section and student.status == 'ACTIVE' and not student.is_archived:
            by_roll[student.roll_no].append(student)

    targets, skipped = {}, []
    for row in rows:
        matches = by_roll.get(row['roll'], [])
        if len(matches) == 1:
            targets[matches[0].pk] = row
        elif matches:
            skipped.append({**row, 'reason': 'More than one student has this roll — choose the section.'})
        else:
            skipped.append({**row, 'reason': 'No active student has this roll.'})

    # Who holds each ID today. Student IDs are unique across all institutions.
    holder = {value.upper(): pk for pk, value in Student.objects.values_list('pk', 'student_id')}

    # A row is impossible when its ID sits with a student this update may not
    # touch. That student then keeps the old ID, which can block another row
    # in turn, so repeat until nothing more drops out.
    kept = set()
    while True:
        blocked = [
            pk for pk, row in targets.items()
            if (owner := holder.get(row['student_id'].upper())) not in (None, pk)
            and (owner not in class_students or owner in kept)
        ]
        if not blocked:
            break
        for pk in blocked:
            row = targets.pop(pk)
            kept.add(pk)
            outside = holder[row['student_id'].upper()] not in class_students
            skipped.append({**row, 'reason': (
                'This ID belongs to a student of another class or institution.' if outside
                else 'This ID belongs to a student whose own row could not be applied.'
            )})

    changes = [
        {
            'pk': pk, 'roll': row['roll'], 'name': class_students[pk].name,
            'section': class_students[pk].section, 'list_name': row['name'],
            'old_id': class_students[pk].student_id, 'new_id': row['student_id'],
            'name_differs': bool(row['name']) and not names_agree(class_students[pk].name, row['name']),
        }
        for pk, row in targets.items() if class_students[pk].student_id != row['student_id']
    ]
    holders = {holder.get(row['student_id'].upper()) for row in targets.values()}
    holders -= {None, *targets}
    moved = [student for pk, student in class_students.items() if pk in holders]
    fresh = _fresh_ids(
        moved, admission_class, set(holder) | {row['student_id'].upper() for row in rows},
    )
    listed_rolls = {row['roll'] for row in rows}
    plan = {
        'changes': sorted(changes, key=lambda item: item['roll']),
        'unchanged': len(targets) - len(changes),
        'displaced': [
            {
                'pk': student.pk, 'roll': student.roll_no, 'name': student.name,
                'section': student.section, 'old_id': student.student_id,
                'new_id': fresh[student.pk], 'archived': student.is_archived,
            }
            for student in moved
        ],
        'skipped': sorted(skipped, key=lambda item: item['roll']),
        'unlisted': [
            {'roll': student.roll_no, 'name': student.name, 'student_id': student.student_id}
            for roll, students in by_roll.items() if roll not in listed_rolls for student in students
        ],
    }
    # Differing names first: those are the rows somebody has to look at.
    plan['changes'].sort(key=lambda item: not item['name_differs'])
    plan['name_differs'] = sum(item['name_differs'] for item in plan['changes'])
    plan['fingerprint'] = hashlib.sha256(
        json.dumps(plan, sort_keys=True, default=str).encode()
    ).hexdigest()
    return plan


def apply_plan(user, institution, admission_class, section, rows, fingerprint):
    """Apply exactly the plan that was previewed.

    Returns ``(plan, applied)``. ``applied`` is False — and nothing is written —
    when students changed in the meantime and the plan is no longer the same.
    """
    with transaction.atomic():
        plan = build_plan(institution, admission_class, section, rows, lock=True)
        if plan['fingerprint'] != fingerprint:
            return plan, False
        moves = plan['changes'] + plan['displaced']
        if not moves:
            return plan, True
        students = {s.pk: s for s in Student.objects.filter(pk__in=[m['pk'] for m in moves])}
        # The column is unique and students swap IDs with each other, so first
        # park everyone on a value no real ID can have, then set the new ones.
        for new_id_for in (lambda move: f"~{move['pk']}", lambda move: move['new_id']):
            for move in moves:
                students[move['pk']].student_id = new_id_for(move)
            Student.objects.bulk_update(students.values(), ['student_id'], batch_size=200)

        entry = record_audit(
            user, 'student_ids_updated_by_roll', Student,
            details={
                'admission_class': admission_class, 'section': section,
                'students_updated': len(plan['changes']), 'students_moved_aside': len(plan['displaced']),
                'ids': [
                    {'student': m['pk'], 'roll': m['roll'], 'old': m['old_id'], 'new': m['new_id']}
                    for m in moves
                ],
            },
        )
        entry.institution = institution
        entry.save(update_fields=['institution'])
    return plan, True
