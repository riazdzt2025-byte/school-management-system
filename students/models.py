import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone
from uuid import uuid4
from django.core.serializers.json import DjangoJSONEncoder
from .photo_uploads import student_photo_upload_to, validate_student_photo


# Groups only exist from class 9 upwards (SSC 9-10 and HSC 11-12). Primary
# (Shishu-5) and junior secondary (6-8) follow one common syllabus, so a
# student there has no group at all.
#
# This list is the single source of truth: StudentForm, the admission forms,
# the Excel import, bulk update and the student-list filter all ask
# Student.class_supports_group() instead of hard-coding ['9','10','11','12'].
GROUPED_CLASS_LABELS = ['9', '10', '11', '12']

# Groups an institution can actually pick at SSC/HSC level. Diploma and
# "General/Non-Group" codes stay in GROUP_CHOICES (legacy rows reference them)
# but are not offered by the admission screens.
GENERAL_GROUP_CODES = ('SCI', 'BUS', 'HUM')

# ---- Religion ------------------------------------------------------------
# The school's students are Muslim or Hindu — there are no Christian, Buddhist
# or other-religion students. The single religion paper a student sits
# follows from that: Hindu students sit Hindu Religion & Moral Education and
# every other student (including a blank legacy value) sits Islam & Moral
# Education.
RELIGION_CHOICES = [
    ('Islam', 'Islam'),
    ('Hindu', 'Hindu'),
]


def parse_religion_label(value):
    """Normalise a free-text religion ('Muslim', 'হিন্দু', 'ISLAM', …) to one
    of 'Islam' / 'Hindu' / 'Christian' / 'Buddhist'. Returns '' when the value
    says nothing recognisable, so callers can decide their own default."""
    text = str(value or '').strip().lower()
    if not text:
        return ''
    if 'hindu' in text or 'হিন্দু' in text:
        return 'Hindu'
    if 'christ' in text or 'খ্রিষ্ট' in text or 'খ্রিস্ট' in text:
        return 'Christian'
    if 'buddh' in text or 'বৌদ্ধ' in text:
        return 'Buddhist'
    if 'islam' in text or 'muslim' in text or 'মুসলিম' in text or 'ইসলাম' in text:
        return 'Islam'
    return ''


def student_religion(value):
    """The religion paper this student sits: 'Hindu' for Hindu students and
    'Islam' for everyone else — the school has no Christian/Buddhist students,
    and a blank or unrecognised legacy value means the default, Islam."""
    return 'Hindu' if parse_religion_label(value) == 'Hindu' else 'Islam'


# ---- Guardian contact number ---------------------------------------------
# One primary contact number per student / admission application:
# "Guardian Contact Number / অভিভাবকের যোগাযোগ নম্বর". The number is always
# stored as a plain string (never a number) so a Bangladeshi mobile's leading
# zero — 01812345678 — survives; it would be the first thing a numeric column
# throws away.
#
# The former Student.contact_no and AdmissionApplication.applicant_contact_no
# columns were removed (migration 0040); any value that differed from the
# guardian number was archived to AuditLog first, so nothing was silently
# lost.
#
# Owner decision (OF-01, 2026-10-01): soft normalisation, strict result.
# Whatever is typed is first normalised — Bangla digits -> ASCII, spaces,
# dashes, dots and parentheses removed, and a +880 / 880 country code turned
# back into the leading 0 — and the result must then be exactly an 11-digit
# Bangladeshi mobile number: 01[3-9] followed by 8 digits. That normalised
# form (e.g. 01812345678) is what is stored. Existing rows are never
# rewritten; the rule applies when a form is saved or an import row is read.
GUARDIAN_CONTACT_RE = r'^01[3-9]\d{8}$'

# Bangla digits typed into the public form are converted to ASCII before
# validation and storage, so '০১৮১২৩৪৫৬৭৮' is saved as '01812345678'.
_BANGLA_DIGIT_TABLE = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')
_CONTACT_SEPARATORS = re.compile(r'[\s\-().]')


def normalize_guardian_contact(value):
    """Normalise a guardian contact number to its stored string form.

    * ``None`` / blank -> ``''``.
    * Bangla digits (০-৯) are translated to ASCII digits.
    * Spaces, dashes, dots and parentheses are removed, and a ``+880`` /
      ``880`` country code becomes the leading ``0`` — but only when what is
      left is purely digits, so text such as ``call the office`` is returned
      as typed (trimmed) and then fails validation with a clear message.
    * A value that arrives as an Excel *numeric* cell (``int``/``float``,
      e.g. ``1812345678``) is converted to a digit string — Excel itself
      drops the leading zero of 01812345678 in a numeric cell — and a
      10-digit number starting with 1 gets the leading zero restored.
      Typed text is never modified this way.
    """
    if value is None:
        return ''
    if isinstance(value, bool):
        return ''
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not value.is_integer():
            return str(value).strip()
        text = str(int(value))
        if len(text) == 10 and text.startswith('1'):
            # A numeric spreadsheet cell dropped the leading zero of a
            # Bangladeshi mobile (01812345678 stored as 1812345678).
            text = '0' + text
    else:
        text = str(value).strip().translate(_BANGLA_DIGIT_TABLE)
        compact = _CONTACT_SEPARATORS.sub('', text)
        if not re.fullmatch(r'\+?\d+', compact):
            return text
        text = compact
    if text.startswith('+880'):
        text = '0' + text[4:]
    elif text.startswith('880') and len(text) == 13:
        text = '0' + text[3:]
    return text


def validate_guardian_contact(value):
    """Reject a non-blank guardian contact that is not an 11-digit
    Bangladeshi mobile number once normalised. A blank value is left to the
    field's own blank/required rule. Accepts raw or already-normalised
    input (normalisation is idempotent)."""
    if not value:
        return
    if not re.match(GUARDIAN_CONTACT_RE, normalize_guardian_contact(value)):
        raise ValidationError(
            GUARDIAN_CONTACT_ERROR,
            code='invalid_guardian_contact',
        )


GUARDIAN_CONTACT_ERROR = (
    'Enter a valid 11-digit Bangladeshi mobile number, e.g. 01812345678 '
    '(spaces, dashes and +880 are accepted and tidied up).'
)


def normalize_class_label(value):
    """'09' and '9' are the same class — ``admission_class`` is a free-text
    CharField written by several screens, so both spellings exist in the
    database. Returns a lowercase, zero-padding-stripped label."""
    label = str(value or '').strip().lower()
    if label.isdigit():
        label = str(int(label))
    return label


def class_label_spellings(value):
    """Every stored spelling of one class label: '9' and '09' (and any other
    zero-padded form of the same number) are the same class, so capacity and
    roll checks must count them together. Returns a sorted, de-duplicated list
    that always contains the label exactly as typed."""
    raw = str(value or '').strip()
    spellings = {raw}
    if raw.isdigit():
        number = str(int(raw))
        spellings.update({number, number.zfill(2)})
    return sorted(s for s in spellings if s)


def class_supports_group(admission_class):
    """True when this class label is one where a group applies (9-12)."""
    return normalize_class_label(admission_class) in GROUPED_CLASS_LABELS


class Institution(models.Model):
    name = models.CharField(max_length=200, unique=True)
    classes = models.CharField(
        max_length=300,
        help_text="Enter classes/semesters separated by commas, e.g.: Shishu,1,2,3,4,5"
    )
    number = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        unique=True,
        verbose_name='Institution number',
        help_text=(
            'The running number the owner uses for this branch — College 1, '
            'School 2, Shishukanon 3, Madrasa 4. It becomes the middle part of '
            'every teacher number here (2011 02 0001).'
        ),
    )

    # Two-digit branch code: 01 … 99. A teacher number carries it, so it has
    # to fit in two digits.
    NUMBER_MIN = 1
    NUMBER_MAX = 99

    def get_class_list(self):
        return [c.strip() for c in self.classes.split(',') if c.strip()]

    @property
    def number_display(self):
        """``2`` -> ``'02'`` (the two digits a teacher number carries)."""
        return '' if self.number is None else f'{self.number:02d}'

    @property
    def short_label(self):
        """``'02 — School 2'``-style label for pickers and printed headers."""
        if self.number is None:
            return self.name
        return f'{self.number_display} — {self.name}'

    @staticmethod
    def next_number():
        """The lowest free branch code, so a new branch gets 3 after 1 and 2."""
        used = set(
            Institution.objects.filter(number__isnull=False)
            .values_list('number', flat=True)
        )
        for candidate in range(Institution.NUMBER_MIN, Institution.NUMBER_MAX + 1):
            if candidate not in used:
                return candidate
        return None

    def clean(self):
        super().clean()
        if self.number is not None and not (
            self.NUMBER_MIN <= self.number <= self.NUMBER_MAX
        ):
            raise ValidationError({
                'number': f'Branch numbers run from {self.NUMBER_MIN} to '
                          f'{self.NUMBER_MAX} (they are two digits inside a '
                          'teacher number).',
            })
        # A teacher number carries this branch number, and those numbers are
        # already printed on salary sheets. Changing the branch number would
        # leave every existing teacher number pointing at another branch, so
        # it is refused while numbered teachers exist.
        if self.pk:
            stored = (
                Institution.objects.filter(pk=self.pk)
                .values_list('number', flat=True).first()
            )
            if stored is not None and stored != self.number and Employee.objects.filter(
                institution_id=self.pk, teacher_no__isnull=False
            ).exclude(teacher_no='').exists():
                raise ValidationError({
                    'number': (
                        f'{self.name} already has numbered teachers (branch '
                        f'{stored:02d}). Their numbers carry this branch number and '
                        'are already on printed sheets, so it cannot be changed.'
                    ),
                })

    def save(self, *args, **kwargs):
        # A branch that is added without a number is numbered in the order the
        # owner adds them (College 1, School 2, Shishukanon 3 …), so a clerk
        # never has to invent one. An explicit number is never overwritten.
        update_fields = kwargs.get('update_fields')
        if self.number is None and (update_fields is None or 'number' in update_fields):
            number = Institution.next_number()
            if number is not None:
                self.number = number
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class InstitutionAccess(models.Model):
    DEPARTMENT_CHOICES = [
        ('Office', 'Office'),
        ('Exam', 'Exam'),
        ('Accounts', 'Accounts'),
        # A teacher signs in to enter marks and to file/submit a correction
        # application for their own classes. Everything they may touch is
        # narrowed to their own assignments (see students.teacher_scope).
        ('Teacher', 'Teacher'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='institution_accesses',
    )
    institution = models.ForeignKey(
        Institution,
        on_delete=models.CASCADE,
        related_name='institution_accesses',
    )
    department = models.CharField(max_length=30, choices=DEPARTMENT_CHOICES)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('user', 'institution', 'department')
        ordering = ['institution__name', 'department']

    def __str__(self):
        return f"{self.user.username} -> {self.institution.name} ({self.department})"


class Student(models.Model):
    GENDER_CHOICES = [
        ('M', 'Male'),
        ('F', 'Female'),
        ('O', 'Other'),
    ]
    GROUP_CHOICES = [
        ('SCI', 'Science'),
        ('BUS', 'Business Studies'),
        ('HUM', 'Humanities'),
        ('DCS', 'Diploma in Computer Science'),
        ('DEL', 'Diploma in Electrical'),
        ('DCV', 'Diploma in Civil'),
        ('GEN', 'General'),
        ('NON', 'Non-Group'),
    ]

    @classmethod
    def class_supports_group(cls, admission_class):
        """True when this class label is one where a group applies (9-12).
        Primary and junior secondary (6-8) have no group at all."""
        return class_supports_group(admission_class)

    @classmethod
    def roll_taken(cls, institution, admission_class, section, roll_no, exclude_pk=None):
        """True when an ACTIVE, non-archived student in the same institution,
        class (zero-padding tolerant) and section already holds this roll
        number. A blank / zero roll never clashes: it means "no roll given"."""
        if not roll_no:
            return False
        qs = cls.objects.filter(
            institution=institution,
            admission_class__in=class_label_spellings(admission_class),
            section=section or '',
            roll_no=roll_no,
            status='ACTIVE',
            is_archived=False,
        )
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)
        return qs.exists()

    @classmethod
    def group_choices_for_class(cls, admission_class):
        """The groups offered for a class: Science / Business Studies /
        Humanities from class 9 up, and nothing at all below that."""
        if not cls.class_supports_group(admission_class):
            return []
        return [(code, label) for code, label in cls.GROUP_CHOICES
                if code in GENERAL_GROUP_CODES]

    institution = models.ForeignKey(
        Institution, on_delete=models.PROTECT, null=True, blank=True
    )
    form_no = models.CharField(max_length=20, blank=True)
    student_id = models.CharField(max_length=20, unique=True, blank=True)
    name = models.CharField(max_length=100)
    admission_class = models.CharField(max_length=10)
    section = models.CharField(max_length=5, blank=True)
    admission_year = models.IntegerField(null=True, blank=True)
    roll_no = models.IntegerField(null=True, blank=True)
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, blank=True)
    religion = models.CharField(max_length=50, blank=True)
    father_name = models.CharField(max_length=100, blank=True)
    # The single primary contact number for a student — required since the
    # unification of every contact column into this one field (the legacy
    # Student.contact_no column was removed in migration 0040).
    guardian_contact_no = models.CharField(
        max_length=20,
        help_text="Guardian's primary contact number, e.g. 01812345678. "
                  'Stored as text so the leading zero is kept.',
    )
    group = models.CharField(max_length=3, choices=GROUP_CHOICES, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='students_created'
    )
    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('TRANSFERRED', 'Transferred'),
        ('DISCONTINUED', 'Discontinued'),
    ]
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='ACTIVE')
    discontinued_at = models.DateTimeField(null=True, blank=True)
    discontinued_reason = models.CharField(max_length=255, blank=True)
    photo = models.ImageField(
        upload_to=student_photo_upload_to,
        blank=True,
        null=True,
        validators=[validate_student_photo],
        help_text='JPG, PNG or GIF; 1 MB max; dimensions 300×300 to 4096×4096 px.',
    )
    # Optional Google Drive link for the student photo. When Google Drive photo
    # sync is enabled (GOOGLE_DRIVE_ENABLED), the uploaded photo is mirrored to
    # the school's Drive folder and its web-view link is stored here. The local
    # ``photo`` field remains the source of truth for printing; this link is a
    # shareable copy kept in sync by students.drive_storage.
    photo_drive_url = models.URLField(
        max_length=500, blank=True, null=True,
        help_text='Read-only share link to the photo on Google Drive, when sync is on.',
    )
    is_archived = models.BooleanField(default=False)
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='archived_students'
    )
    pre_archive_status = models.CharField(max_length=15, blank=True)
    restored_at = models.DateTimeField(null=True, blank=True)
    restored_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='restored_students'
    )

    def save(self, *args, **kwargs):
        if not self.class_supports_group(self.admission_class):
            # A junior-secondary student has no group; drop anything that got
            # typed or imported into the field so it never reaches the DB.
            self.group = ''

        if not self.admission_year:
            from django.utils import timezone
            self.admission_year = timezone.now().year

        if not self.student_id:
            class_code = str(self.admission_class).zfill(2)
            count = Student.objects.filter(
                admission_year=self.admission_year,
                admission_class=self.admission_class
            ).count() + 1

            # A failed or partial import leaves holes in the numbering, and a
            # count-based id can land on a suffix that is already taken, which
            # turned into an IntegrityError that silently skipped import rows.
            # Step over anything that is in use.
            while Student.objects.filter(
                student_id=f"{self.admission_year}{class_code}{count:03d}"
            ).exists():
                count += 1

            if count > 999:
                raise ValueError(
                    f"More than 999 students have already been admitted to class ({self.admission_class}) for the year {self.admission_year}."
                )

            self.student_id = f"{self.admission_year}{class_code}{count:03d}"

        if not self.form_no:
            last = Student.objects.exclude(form_no='').order_by('-form_no').first()
            self.form_no = str(int(last.form_no) + 1) if last and last.form_no.isdigit() else "30001"

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.student_id})"

    def last_registration(self):
        """Returns the student's most recent registration info from the latest
        promotion history that has not been rolled back — Year (batch.session),
        Class, Section, Roll. Returns None if no promotion history exists."""
        history = (
            self.promotion_history
            .filter(rolled_back_at__isnull=True)
            .select_related('batch')
            .order_by('-promoted_at')
            .first()
        )
        if not history:
            return None
        return {
            'year': history.batch.session,
            'admission_class': history.source_class,
            'section': history.source_section,
            'roll_no': history.source_roll_no,
        }


class SectionCapacity(models.Model):
    """Seat limit: determines the maximum number of ACTIVE students that can be
    admitted to a given Institution + Class + Section. If no row exists, there
    is no limit for that Class/Section."""
    institution = models.ForeignKey(
        Institution, on_delete=models.CASCADE, related_name='section_capacities'
    )
    admission_class = models.CharField(max_length=10)
    section = models.CharField(max_length=5, blank=True)
    capacity = models.PositiveIntegerField(default=45)

    class Meta:
        ordering = ['institution', 'admission_class', 'section']
        constraints = [
            models.UniqueConstraint(
                fields=['institution', 'admission_class', 'section'],
                name='unique_section_capacity',
            ),
        ]

    def __str__(self):
        label = f"{self.institution} / Class {self.admission_class}"
        if self.section:
            label += f" / Section {self.section}"
        return f"{label} (limit {self.capacity})"

    @classmethod
    def seats_taken(cls, institution, admission_class, section):
        return Student.objects.filter(
            institution=institution,
            admission_class__in=class_label_spellings(admission_class),
            section=section,
            status='ACTIVE',
        ).count()

    @classmethod
    def _rows_for(cls, institution, admission_class, section):
        """Capacity rows for this class/section, the exact spelling first."""
        exact = str(admission_class or '').strip()
        rows = list(cls.objects.filter(
            institution=institution,
            admission_class__in=class_label_spellings(admission_class),
            section=section,
        ))
        rows.sort(key=lambda row: row.admission_class != exact)
        return rows

    @classmethod
    def get_limit(cls, institution, admission_class, section):
        rows = cls._rows_for(institution, admission_class, section)
        return rows[0].capacity if rows else None

    @classmethod
    def lock_for_update(cls, institution, admission_class, section):
        """Lock the capacity row for this class/section (if one exists).

        Two approvals or imports filling the last seat must not both pass
        ``has_room``. Taking this row lock inside a transaction serialises them:
        the second writer waits, then counts the seat the first one just took.
        No row means no limit, so there is nothing to serialise. Must be called
        inside ``transaction.atomic()``."""
        return (
            cls.objects.select_for_update()
            .filter(
                institution=institution,
                admission_class__in=class_label_spellings(admission_class),
                section=section,
            )
            .order_by('pk')
            .first()
        )

    @classmethod
    def has_room(cls, institution, admission_class, section, exclude_student_id=None):
        """Checks whether there is room within the configured limit.
        If no limit is configured, returns True (unrestricted)."""
        limit = cls.get_limit(institution, admission_class, section)
        if limit is None:
            return True
        taken = cls.seats_taken(institution, admission_class, section)
        if exclude_student_id:
            already_counted = Student.objects.filter(
                pk=exclude_student_id, institution=institution,
                admission_class__in=class_label_spellings(admission_class),
                section=section, status='ACTIVE',
            ).exists()
            if already_counted:
                taken -= 1
        return taken < limit


class PromotionBatch(models.Model):
    session = models.CharField(max_length=20)
    from_class = models.CharField(max_length=10)
    from_section = models.CharField(max_length=5, blank=True)
    to_class = models.CharField(max_length=10)
    to_section = models.CharField(max_length=5, blank=True)
    # Per-institution promotion scope (D-9). A promotion run is for a single
    # institution (each batch is created from one class/section of one school),
    # so the batch carries the institution it promoted. Nullable so legacy
    # (pre-column) batches remain readable by admin; hidden from scoped clerks.
    institution = models.ForeignKey(
        Institution, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='promotion_batches',
    )
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='promotion_batches')
    created_at = models.DateTimeField(auto_now_add=True)
    rolled_back_at = models.DateTimeField(null=True, blank=True)
    rollback_actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='promotion_rollbacks')

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f"{self.session}: {self.from_class} -> {self.to_class} ({self.created_at:%Y-%m-%d})"


class StudentPromotionHistory(models.Model):
    batch = models.ForeignKey(PromotionBatch, on_delete=models.CASCADE, related_name='student_history')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='promotion_history')
    source_class = models.CharField(max_length=10)
    source_section = models.CharField(max_length=5, blank=True)
    source_roll_no = models.IntegerField(null=True, blank=True)
    target_class = models.CharField(max_length=10)
    target_section = models.CharField(max_length=5, blank=True)
    promoted_at = models.DateTimeField(auto_now_add=True)
    rolled_back_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['student__name', 'id']
        constraints = [models.UniqueConstraint(fields=['batch', 'student'], name='unique_promotion_batch_student')]

    def __str__(self):
        return f"{self.student} ({self.source_class} -> {self.target_class})"


class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs')
    action = models.CharField(max_length=100)
    model_name = models.CharField(max_length=100)
    object_id = models.CharField(max_length=100, blank=True)
    object_repr = models.CharField(max_length=255, blank=True)
    # The institution the audited object belongs to (deny-by-default: rows
    # with NULL — system-level actions and everything logged before this
    # column existed — are visible to admin/staff only, never to an
    # institution-bound user). record_audit fills it in from the object.
    institution = models.ForeignKey(Institution, on_delete=models.PROTECT, null=True, blank=True, related_name='audit_logs')
    timestamp = models.DateTimeField(auto_now_add=True)
    snapshot = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    details = models.JSONField(default=dict, encoder=DjangoJSONEncoder)

    class Meta:
        ordering = ['-timestamp', '-id']

    def __str__(self):
        return f"{self.action} {self.model_name} {self.object_id}".strip()


class AdmissionApplication(models.Model):
    STATUS_CHOICES = [
        ('SUBMITTED', 'Submitted'),
        ('OFFICE_APPROVED', 'Office approved'),
        ('ACCOUNT_PENDING', 'Accounts pending'),
        ('PAYMENT_APPROVED', 'Payment approved'),
        ('REJECTED', 'Rejected'),
        ('ENROLLED', 'Enrolled'),
    ]

    application_number = models.CharField(max_length=30, unique=True, blank=True)
    institution = models.ForeignKey(Institution, on_delete=models.PROTECT, related_name='admission_applications')
    applicant_name = models.CharField(max_length=100)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=1, choices=Student.GENDER_CHOICES, blank=True)
    religion = models.CharField(max_length=50, blank=True)
    applicant_address = models.TextField(blank=True)
    guardian_name = models.CharField(max_length=100)
    guardian_relation = models.CharField(max_length=50, blank=True)
    # The single primary contact number for an application (the legacy
    # applicant_contact_no column was removed in migration 0040).
    guardian_contact_no = models.CharField(
        max_length=20,
        help_text="Guardian's primary contact number, e.g. 01812345678. "
                  'Stored as text so the leading zero is kept.',
    )
    guardian_address = models.TextField(blank=True)
    # Optional applicant photo (internal admission form only — public form
    # does not accept photos to reduce spam/rate-limit risk). Uploaded to
    # 'admission_photos/' subdirectory. Max 1MB, JPG/PNG/GIF only (validated
    # in the form, not the model).
    applicant_photo = models.ImageField(upload_to='admission_photos/', blank=True, null=True)
    requested_class = models.CharField(max_length=10)
    requested_group = models.CharField(max_length=3, choices=Student.GROUP_CHOICES, blank=True)
    requested_section = models.CharField(max_length=5, blank=True)
    session = models.CharField(max_length=20, help_text='e.g. 2026-2027')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='SUBMITTED')
    office_actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='office_admission_applications')
    office_action_at = models.DateTimeField(null=True, blank=True)
    office_remarks = models.TextField(blank=True)
    account_actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='account_admission_applications')
    account_action_at = models.DateTimeField(null=True, blank=True)
    account_remarks = models.TextField(blank=True)
    payment_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment_date = models.DateField(null=True, blank=True)
    payment_purpose = models.CharField(max_length=100, default='Admission Fee')
    next_step = models.CharField(max_length=100, blank=True)
    enrolled_student = models.OneToOneField(Student, on_delete=models.PROTECT, null=True, blank=True, related_name='admission_application')
    submitted_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.application_number:
            self.application_number = f"APP-{uuid4().hex[:12].upper()}"
        if not self.next_step:
            self.next_step = 'Office review'
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.application_number} - {self.applicant_name}"


# The parts a subject's total can be split into. ``max_field`` lives on the
# marks configuration (Subject / SubjectMarkSetting), ``obtained_field`` on the
# stored ExamMark row. A model that has no column for a part simply never
# offers it — e.g. Weekly Test only makes sense per exam type, so it exists on
# SubjectMarkSetting but not on the global Subject defaults.
MARK_PARTS = [
    {'key': 'cq', 'label': 'CQ', 'max_field': 'cq_marks', 'obtained_field': 'cq_obtained'},
    {'key': 'mcq', 'label': 'MCQ', 'max_field': 'mcq_marks', 'obtained_field': 'mcq_obtained'},
    {'key': 'practical', 'label': 'Practical', 'max_field': 'practical_marks', 'obtained_field': 'practical_obtained'},
    {'key': 'weekly_test', 'label': 'Weekly Test', 'max_field': 'weekly_test_marks', 'obtained_field': 'weekly_test_obtained'},
]


class MarksConfigMixin(models.Model):
    """Shared shape of "how is this subject marked" for one exam.

    Implemented by :class:`Subject` (institution-wide defaults) and
    :class:`SubjectMarkSetting` (per class + exam type override). ``result_utils``
    and the marks views only talk to this interface, which is why a subject can
    be marked with any combination of CQ / MCQ / Practical / Weekly Test without
    the callers caring which model the numbers came from.
    """
    pass_percentage = models.PositiveIntegerField(
        default=40,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text='Pass mark as a percentage of Full Marks. SSC rule is 40.',
    )
    require_all_parts_pass = models.BooleanField(
        default=False,
        help_text='Failing any single part (CQ, MCQ, Practical, Weekly Test) fails the whole subject.',
    )

    class Meta:
        abstract = True

    @property
    def parts(self):
        """Configured parts as [{'key','label','max_marks'}], in table order."""
        configured = []
        for part in MARK_PARTS:
            max_marks = getattr(self, part['max_field'], None)
            if max_marks:
                configured.append({
                    'key': part['key'],
                    'label': part['label'],
                    'max_marks': max_marks,
                    'input_name': part['key'],
                })
        return configured

    @property
    def has_parts(self):
        return bool(self.parts)

    @property
    def parts_total(self):
        return sum(part['max_marks'] for part in self.parts)

    @property
    def parts_match_full_marks(self):
        """False when the configured parts do not add up to Full Marks.

        With no parts configured the whole total is entered as one number, so
        there is nothing to add up and this is True.
        """
        return not self.has_parts or self.parts_total == self.full_marks

    @property
    def pass_marks(self):
        return round(self.full_marks * self.pass_percentage / 100, 1)

    def part_pass_marks(self, max_marks):
        """Pass mark for one part, using the same percentage as the subject."""
        return round(max_marks * self.pass_percentage / 100, 1)

    @property
    def has_cq_mcq_split(self):
        """Kept for existing callers: True when CQ and MCQ are both configured."""
        return self.cq_marks is not None and self.mcq_marks is not None


class Subject(MarksConfigMixin):
    CATEGORY_CHOICES = [
        ('COMPULSORY', 'Compulsory Group'),
        ('OPTIONAL', 'Optional Group'),
        ('FOURTH', '4th Subject'),
        ('VOCATIONAL', 'Vocational'),
        ('RELIGION', 'Religion & Moral Education'),
        ('OTHER', 'Other'),
    ]

    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=100)
    full_marks = models.IntegerField(default=100)
    cq_marks = models.PositiveIntegerField(null=True, blank=True, help_text='Leave blank if this subject has no CQ/MCQ split')
    mcq_marks = models.PositiveIntegerField(null=True, blank=True, help_text='Leave blank if this subject has no CQ/MCQ split')
    practical_marks = models.PositiveIntegerField(
        null=True, blank=True,
        help_text='Leave blank if this subject has no practical exam (e.g. Physics: 75 theory + 25 practical)',
    )
    category = models.CharField(max_length=12, choices=CATEGORY_CHOICES, default='OTHER')
    display_order = models.PositiveIntegerField(
        default=0,
        help_text='Lower numbers appear first in result sheets and subject lists. Use this to control the serial order of subjects.',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='subjects_created'
    )

    class Meta:
        ordering = ['display_order', 'name']

    def __str__(self):
        return self.name


class SubjectRequirement(models.Model):
    """
    Defines which subjects apply to which Institution + Class + Group.
    One row = one subject's rule for a specific class (and group, if applicable).
    """
    REQUIREMENT_TYPE_CHOICES = [
        ('MANDATORY', 'Mandatory'),
        ('OPTIONAL', 'Optional (student chooses one from the same set)'),
        ('CONDITIONAL', 'Conditional (auto-added when condition matches)'),
    ]

    institution = models.ForeignKey(Institution, on_delete=models.CASCADE, related_name='subject_requirements')
    admission_class = models.CharField(max_length=10, help_text="e.g. 9, 10, 11, 12")
    group = models.CharField(
        max_length=3, choices=Student.GROUP_CHOICES, blank=True,
        help_text="Leave blank if this subject applies regardless of group."
    )
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='requirements')
    requirement_type = models.CharField(max_length=12, choices=REQUIREMENT_TYPE_CHOICES, default='MANDATORY')
    optional_set_key = models.CharField(max_length=50, blank=True)
    condition_religion = models.CharField(max_length=50, blank=True)

    class Meta:
        ordering = ['institution', 'admission_class', 'group', 'requirement_type', 'subject__display_order', 'subject__name']
        constraints = [
            models.UniqueConstraint(
                fields=['institution', 'admission_class', 'group', 'subject'],
                name='unique_subject_requirement_per_class_group',
            ),
        ]

    def __str__(self):
        scope = f"{self.institution} / Class {self.admission_class}"
        if self.group:
            scope += f" / {self.get_group_display()}"
        return f"{scope} — {self.subject.name} ({self.get_requirement_type_display()})"


class StudentSubjectChoice(models.Model):
    """
    Records which OPTIONAL subject a specific student chose (e.g. Agriculture vs
    Higher Math). Mandatory and conditional subjects don't need a row here — they're
    derived automatically from SubjectRequirement at read-time.
    """
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='subject_choices')
    requirement = models.ForeignKey(SubjectRequirement, on_delete=models.CASCADE, related_name='chosen_by')

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'requirement'],
                name='unique_student_subject_choice',
            ),
        ]

    def __str__(self):
        return f"{self.student.name} chose {self.requirement.subject.name}"


class StudentSubject(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='subjects')
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    marks = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.student.name} - {self.subject.name}"


class DocumentSequence(models.Model):
    """Monotonic year-wise counter behind TC and certificate numbers.

    Printed numbers are quoted on paper, so they must be unique *and* must
    never be handed out twice. The earlier ``count() + 1`` scheme was neither:
    two rows sharing a number raised an IntegrityError (a 500 on screen), and
    purging the row that used a number handed the same number out again to the
    next student. A counter row outlives the documents it numbered, so a
    deleted number stays spent.
    """

    # ``'TC-2026'`` / ``'CERT-STUDY-2026'`` — one counter per year (and per
    # certificate type, because each type has its own prefix and sequence).
    scope = models.CharField(max_length=64, unique=True)
    last_number = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # Internal bookkeeping — nothing is granted or checked against it.
        default_permissions = ()

    def __str__(self):
        return f'{self.scope} -> {self.last_number}'


def next_document_sequence_number(scope, *, seed=0):
    """Allocate the next number for ``scope`` and return it.

    The counter row is locked for the whole read-increment-write, so two clerks
    issuing at the same moment get different numbers (Postgres; on SQLite this
    is a no-op, as everywhere else in this codebase). ``seed`` lifts a missing
    or lagging counter to the highest number already in use, which is how
    legacy/hand-typed numbers are respected when the counter is first created.
    """
    with transaction.atomic():
        DocumentSequence.objects.get_or_create(scope=scope, defaults={'last_number': seed})
        sequence = DocumentSequence.objects.select_for_update().get(scope=scope)
        if sequence.last_number < seed:
            sequence.last_number = seed
        sequence.last_number += 1
        sequence.save(update_fields=['last_number', 'updated_at'])
        return sequence.last_number


def _highest_sequence(numbers):
    """Largest ``...-NNN`` tail in ``numbers``, ignoring unparseable strings."""
    highest = 0
    for number in numbers:
        try:
            highest = max(highest, int(str(number).rsplit('-', 1)[-1]))
        except (TypeError, ValueError):
            continue
    return highest


class TransferCertificate(models.Model):
    student = models.OneToOneField(
        Student, on_delete=models.CASCADE, related_name='transfer_certificate'
    )
    tc_number = models.CharField(max_length=20, unique=True, blank=True)
    issue_date = models.DateField(auto_now_add=True)
    reason = models.CharField(max_length=200, blank=True)
    remarks = models.TextField(blank=True)
    issued_by = models.CharField(max_length=100, blank=True)

    def save(self, *args, **kwargs):
        if not self.tc_number:
            self.tc_number = self._allocate_tc_number()
        super().save(*args, **kwargs)

    def _allocate_tc_number(self):
        year = timezone.now().year
        scope = f'TC-{year}'
        taken = set(
            TransferCertificate.objects.filter(issue_date__year=year)
            .values_list('tc_number', flat=True)
        )
        for _ in range(10):
            sequence = next_document_sequence_number(
                scope, seed=_highest_sequence(taken),
            )
            number = f"TC-{year}-{sequence:03d}"
            if number not in taken:
                return number
            taken.add(number)
        raise ValidationError(f'Could not allocate a free TC number for {year}.')

    def __str__(self):
        return f"{self.tc_number} - {self.student.name}"


class Certificate(models.Model):
    CERTIFICATE_TYPE_CHOICES = [
        ('CHARACTER', 'Character Certificate'),
        ('STUDY', 'Study Certificate'),
        ('BONAFIDE', 'Bonafide Certificate'),
    ]

    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name='certificates'
    )
    certificate_type = models.CharField(max_length=15, choices=CERTIFICATE_TYPE_CHOICES)
    certificate_number = models.CharField(max_length=20, unique=True, blank=True)
    issue_date = models.DateField(auto_now_add=True)
    purpose = models.CharField(max_length=200, blank=True)
    issued_by = models.CharField(max_length=100, blank=True)

    def save(self, *args, **kwargs):
        if not self.certificate_number:
            self.certificate_number = self._allocate_certificate_number()
        super().save(*args, **kwargs)

    def _allocate_certificate_number(self):
        year = timezone.now().year
        prefix = self.certificate_type[:3]
        scope = f'CERT-{self.certificate_type}-{year}'
        taken = set(
            Certificate.objects.filter(
                issue_date__year=year, certificate_type=self.certificate_type,
            ).values_list('certificate_number', flat=True)
        )
        for _ in range(10):
            sequence = next_document_sequence_number(
                scope, seed=_highest_sequence(taken),
            )
            number = f"{prefix}-{year}-{sequence:03d}"
            if number not in taken:
                return number
            taken.add(number)
        raise ValidationError(
            f'Could not allocate a free certificate number for {year} ({self.certificate_type}).'
        )

    def __str__(self):
        return f"{self.certificate_number} - {self.student.name}"


class Exam(models.Model):
    EXAM_TYPE_CHOICES = [
        ('FIRST_TERM', 'First Term'),
        ('SECOND_TERM', 'Second Term'),
        ('THIRD_TERM', 'Third Term'),
        ('PRE_TEST_EXAM', 'Pre Test Exam'),
        ('TEST_EXAM', 'Test Exam'),
        ('MODEL_TEST_1', 'Model Test-1'),
        ('MODEL_TEST_2', 'Model Test-2'),
        ('MODEL_TEST_3', 'Model Test-3'),
        ('FINAL_TERM', 'Final Term'),
        ('MID_TERM_1', 'Mid Term-1'),
        ('MID_TERM_2', 'Mid Term-2'),
        ('MID_TERM_3', 'Mid Term-3'),
    ]

    name = models.CharField(max_length=100)
    exam_type = models.CharField(max_length=15, choices=EXAM_TYPE_CHOICES)
    institution = models.ForeignKey(Institution, on_delete=models.PROTECT, null=True, blank=True)
    admission_class = models.CharField(max_length=10)
    section = models.CharField(max_length=5, blank=True, help_text='Leave blank to include all sections')
    group = models.CharField(max_length=5, choices=Student.GROUP_CHOICES, blank=True)
    session = models.CharField(max_length=20, help_text='e.g. 2025-2026')
    exam_date = models.DateField(null=True, blank=True)
    is_published = models.BooleanField(default=False)
    special_result_enabled = models.BooleanField(
        default=False,
        help_text='Allow the separate English-language Special Exam result by total marks.',
    )

    # ---- Special exam (বৃত্তি পরীক্ষা / competitive test) ----------------
    # A normal exam is a register: its cohort is "class + section + group" and
    # its papers are the ones assigned to that class. A special exam is the
    # opposite — the candidates and the papers are picked by hand, so any
    # student of the institution can sit it regardless of class or group
    # (a class-8 scholarship test a few class-9 students also sit, say).
    # ``admission_class`` is still kept: it drives the Mark Evaluation marks
    # distribution (full marks / CQ / MCQ / pass %) and the printed heading.
    is_special = models.BooleanField(
        default=False,
        help_text='Special exam (scholarship / competitive test): candidates '
                  'and papers are picked by hand instead of following the '
                  'class register.',
    )
    special_students = models.ManyToManyField(
        'Student', blank=True, related_name='special_exams',
        help_text='Candidates of a special exam, chosen by hand.',
    )
    special_subjects = models.ManyToManyField(
        'Subject', blank=True, related_name='special_exams',
        help_text='Papers a special exam is held on.',
    )

    def __str__(self):
        return f"{self.name} ({self.get_exam_type_display()}) - Class {self.admission_class}"


class SpecialExamRankOrder(models.Model):
    """Saved manual ordering for one equal-total group in a Special Exam.

    These rows only affect the separate total-marks report, and are applied
    only while the whole set of students still has the same total.
    """
    exam = models.ForeignKey(
        Exam, on_delete=models.CASCADE, related_name='special_rank_orders',
    )
    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name='special_exam_rank_orders',
    )
    group = models.CharField(max_length=5, blank=True)
    total_marks = models.DecimalField(max_digits=10, decimal_places=2)
    order = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['exam', 'student', 'group'],
                name='unique_special_exam_student_order',
            ),
            models.UniqueConstraint(
                fields=['exam', 'group', 'total_marks', 'order'],
                name='unique_special_exam_tie_order',
            ),
        ]


class SubjectMarkSetting(MarksConfigMixin):
    """
    Full Marks / CQ / MCQ / Practical / Weekly Test for a specific
    Institution + Class + Subject + Exam Type + Group. If no row exists for a given
    exam, the system falls back to the Subject's own global defaults
    (full_marks/cq_marks/mcq_marks/practical_marks and their pass rules).

    ``group`` is blank for the default that applies to every group of the
    class. When a group-specific row exists (e.g. SCI), it overrides the
    blank-group default for students of that group. See
    :func:`students.result_utils.get_subject_marks` for the resolution chain:
    group-specific -> blank-group -> Subject defaults.
    """
    institution = models.ForeignKey(Institution, on_delete=models.CASCADE, related_name='mark_settings')
    admission_class = models.CharField(max_length=10, help_text="e.g. 6, 9, 10")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='mark_settings')
    exam_type = models.CharField(max_length=15, choices=Exam.EXAM_TYPE_CHOICES)
    group = models.CharField(
        max_length=3,
        choices=Student.GROUP_CHOICES,
        blank=True,
        default='',
        help_text="Leave blank for the default that applies to every group; pick a group (e.g. Science) for a group-specific override. Groups only apply to classes 9-12.",
    )
    full_marks = models.PositiveIntegerField(default=100, validators=[MinValueValidator(1)])
    cq_marks = models.PositiveIntegerField(null=True, blank=True)
    mcq_marks = models.PositiveIntegerField(null=True, blank=True)
    practical_marks = models.PositiveIntegerField(null=True, blank=True)
    weekly_test_marks = models.PositiveIntegerField(
        null=True, blank=True,
        help_text='Only used for exam types that carry a weekly test (e.g. Mid Term).',
    )
    is_active = models.BooleanField(
        default=True,
        help_text='Only checked subjects are offered for marks entry and counted in results for this exam type.',
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['institution', 'admission_class', 'subject', 'exam_type', 'group'],
                name='unique_institution_class_subject_examtype_group',
            ),
        ]

    def clean(self):
        super().clean()
        # Groups only exist from class 9 upwards.
        if not class_supports_group(self.admission_class) and self.group:
            raise ValidationError({'group': 'Group must be blank for classes below 9 (no group applies).'})
        if self.group and self.group not in dict(Student.GROUP_CHOICES):
            raise ValidationError({'group': f'Invalid group code: {self.group}.'})
        if self.full_marks is not None and self.full_marks <= 0:
            raise ValidationError({'full_marks': 'Full Marks must be greater than 0.'})
        if self.pass_percentage is not None and not (0 <= self.pass_percentage <= 100):
            raise ValidationError({'pass_percentage': 'Pass % must be between 0 and 100.'})
        # Note: parts sum (exact vs <=) and weekly_test exam-type restriction are
        # enforced in the Mark Evaluation view (owner decision 2026-09-20: exact
        # sum and MID-only weekly test). The model stays permissive so legacy
        # mismatched rows and the MarksParts tests that deliberately create
        # mismatched configs remain valid at the DB layer; the mismatch is
        # surfaced as a warning on the entry pages, not a hard DB rejection.

    def save(self, *args, **kwargs):
        # Enforce group blank for non-group classes at save time as well (forms may bypass clean).
        if not class_supports_group(self.admission_class):
            self.group = ''
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        base = f"{self.institution} - Class {self.admission_class} - {self.subject.name} - {self.get_exam_type_display()}"
        if self.group:
            base += f" - {self.get_group_display()}"
        return base

class ExamMark(models.Model):
    """One student's mark in one subject of one exam.

    ``marks_obtained`` is the total and is always kept in step with the part
    columns. A part column stays ``None`` while nothing was entered for it,
    which is deliberately different from ``0``: an empty box means the student
    did not sit that paper, a 0 means they sat it and scored nothing.
    """
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='marks')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='exam_marks')
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    marks_obtained = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    cq_obtained = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    mcq_obtained = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    practical_obtained = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    weekly_test_obtained = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    @classmethod
    def obtained_field(cls, part_key):
        """ExamMark column holding the entered value for a marks part."""
        return next(part['obtained_field'] for part in MARK_PARTS if part['key'] == part_key)

    def part_obtained(self, part_key):
        return getattr(self, self.obtained_field(part_key), None)
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['exam', 'student', 'subject'],
                name='unique_exam_student_subject',
            ),
        ]

    def __str__(self):
        return f"{self.student.name} - {self.subject.name} - {self.exam.name}: {self.marks_obtained}"


class GateDutyRecord(models.Model):
    """One student's gate-duty discipline note for one day.

    Gate duty is the morning check a teacher does at the school gate: hair cut,
    nails cut, belt worn, on time (not late), proper uniform. Each of those is a
    simple yes/no observed on the spot, plus a free-text note for anything else.

    The row is keyed by (institution, student, date) so a given student has at
    most one discipline note per day -- re-saving the same day overwrites it
    rather than creating a duplicate. Reports roll these up by week, month and
    year for the whole institution (or a class/section) without any separate
    aggregation table.
    """
    institution = models.ForeignKey(
        Institution, on_delete=models.CASCADE, related_name='gate_duty_records',
    )
    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name='gate_duty_records',
    )
    date = models.DateField()

    # Observed discipline flags. ``True`` = the requirement WAS met (hair cut,
    # nails cut, belt worn, on time, uniform OK). A blank/``None`` means the
    # teacher did not record that item that day, which is distinct from a known
    # failure. We store them nullable so a quick gate check can record only the
    # items the teacher actually looked at.
    hair_cut = models.BooleanField(null=True, blank=True)
    nails_cut = models.BooleanField(null=True, blank=True)
    belt = models.BooleanField(null=True, blank=True)
    on_time = models.BooleanField(null=True, blank=True)
    uniform_ok = models.BooleanField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='gate_duty_records_created',
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['institution', 'student', 'date'],
                name='unique_gate_duty_per_student_day',
            ),
        ]
        ordering = ['-date', 'student__roll_no', 'student__name']

    def __str__(self):
        return f"Gate duty {self.student.name} on {self.date}"


class MarkCorrectionRequest(models.Model):
    """A printed, signed request to change one student's mark in one subject.

    The exam department own the printed result, so a mark is never silently
    edited: the office files a request (DRAFT), the subject teacher checks it
    and submits it (SUBMITTED), and only an exam-department approval writes the
    corrected number into ``ExamMark``. Until then the requested marks live
    here and nowhere else — no result sheet, register or ranking reads this
    table, which is what keeps a pending request invisible on paper.

    A rejected request keeps its reason and stays on file; nothing is deleted,
    so the examination department always holds the proof it signed off (or
    refused) a change.
    """

    STATUS_CHOICES = [
        ('DRAFT', 'Draft — with the office'),
        ('SUBMITTED', 'Submitted — awaiting exam department'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('WITHDRAWN', 'Withdrawn'),
    ]

    # What the request is about. This first version covers subject marks; a
    # second kind (roll number, say) can be added without a second table.
    KIND_CHOICES = [
        ('MARKS', 'Subject mark correction'),
    ]

    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default='MARKS')

    # Institution/class/section are copied from the student at file time (not
    # read through the FK) so the printed application still says which class
    # the student was in when it was signed, even after a promotion.
    institution = models.ForeignKey(
        Institution, on_delete=models.PROTECT, related_name='mark_correction_requests',
    )
    exam = models.ForeignKey(Exam, on_delete=models.PROTECT, related_name='mark_correction_requests')
    student = models.ForeignKey(
        Student, on_delete=models.PROTECT, related_name='mark_correction_requests',
    )
    subject = models.ForeignKey(
        Subject, on_delete=models.PROTECT, related_name='mark_correction_requests',
    )
    admission_class = models.CharField(max_length=10)
    section = models.CharField(max_length=5, blank=True)
    group = models.CharField(max_length=5, blank=True)

    # What the register says now, and what it should say. The snapshot lets the
    # printed application show "was 45, sought 55" even if somebody corrected
    # the mark through another path in the meantime — and the approval refuses
    # to apply a request whose snapshot no longer matches, so a second change
    # cannot ride on the first one's approval.
    current_total = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    current_parts = models.JSONField(default=dict, blank=True)
    requested_total = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    requested_parts = models.JSONField(default=dict, blank=True)

    reason = models.TextField(
        help_text='Why the mark changes — printed on the signed application.',
    )

    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='DRAFT')

    # The two actors the owner described: the office files, the subject teacher
    # checks and submits, the examination department decides.
    filed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='mark_correction_requests_filed',
    )
    filed_at = models.DateTimeField(null=True, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='mark_correction_requests_submitted',
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    teacher_note = models.CharField(max_length=200, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='mark_correction_requests_decided',
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(
        blank=True, help_text='Required when a request is rejected.',
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        constraints = [
            # One open request per student/exam/subject: two competing
            # corrections for the same mark would make "which one is the
            # register?" unanswerable on paper.
            models.UniqueConstraint(
                fields=['exam', 'student', 'subject'],
                condition=~models.Q(status__in=['APPROVED', 'REJECTED', 'WITHDRAWN']),
                name='unique_open_mark_correction',
            ),
        ]

    def __str__(self):
        return (
            f'{self.student.name} · {self.subject.name} · {self.exam.name} '
            f'({self.get_status_display()})'
        )

    # -- small helpers the templates and views share -----------------------
    @property
    def is_open(self):
        return self.status in ('DRAFT', 'SUBMITTED')

    @property
    def is_pending(self):
        return self.status == 'SUBMITTED'

    @property
    def is_editable(self):
        """Only a draft can still be corrected — a submitted sheet is signed."""
        return self.status == 'DRAFT'

    @property
    def can_be_approved(self):
        return self.status in ('DRAFT', 'SUBMITTED')

    @property
    def delta(self):
        if self.current_total is None or self.requested_total is None:
            return None
        return self.requested_total - self.current_total


class SeatPlan(models.Model):
    ROOM_TYPE_CHOICES = [
        ('INDOOR', 'Indoor'),
        ('OUTDOOR', 'Outdoor'),
    ]

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='seat_plans')
    room_name = models.CharField(max_length=50)
    room_type = models.CharField(max_length=10, choices=ROOM_TYPE_CHOICES, default='INDOOR')
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    seat_no = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['exam', 'student'], name='unique_exam_seat_student'),
            models.UniqueConstraint(fields=['exam', 'room_name', 'seat_no'], name='unique_exam_room_seat'),
        ]
        ordering = ['room_name', 'seat_no']

    def __str__(self):
        return f"{self.exam.name} - {self.room_name} Seat {self.seat_no} - {self.student.name}"


# Teacher numbers are long, spoken-on-the-phone identifiers, not a display
# serial: they begin with the school's founding year (২০১১ ⇒ 2011), carry the
# owner's own branch number (College 1, School 2, Shishukanon 3, Madrasa 4 …)
# and end with a serial that starts again at 1 in every branch:
#
#     2011 02 0001   →  School 2's first teacher
#     2011 01 0007   →  College 1's seventh teacher
#
# One number per employee across the whole system (``teacher_no`` is unique), and
# the branch part makes a number self-explanatory on a salary sheet.
TEACHER_NUMBER_YEAR_PREFIX = '2011'
TEACHER_NUMBER_BRANCH_WIDTH = 2
TEACHER_NUMBER_SEQUENCE_WIDTH = 4
# Serial counters are per branch: 'TEACHER-02', 'TEACHER-01' …
TEACHER_NUMBER_SCOPE = 'TEACHER'


def teacher_number_branch(teacher_number):
    """The branch code inside a teacher number (``int``), or ``None``."""
    text = str(teacher_number or '').strip()
    if not text.startswith(TEACHER_NUMBER_YEAR_PREFIX):
        return None
    if len(text) != (len(TEACHER_NUMBER_YEAR_PREFIX) + TEACHER_NUMBER_BRANCH_WIDTH
                     + TEACHER_NUMBER_SEQUENCE_WIDTH):
        return None
    branch = text[len(TEACHER_NUMBER_YEAR_PREFIX):][:TEACHER_NUMBER_BRANCH_WIDTH]
    if not branch.isdigit():
        return None
    # Branch codes start at 1 (College 1, School 2 …), so 00 is not a branch.
    return int(branch) or None


def teacher_number_serial(teacher_number):
    """The running serial inside a teacher number, or ``None`` if unparseable."""
    text = str(teacher_number or '').strip()
    if teacher_number_branch(text) is None:
        return None
    tail = text[-TEACHER_NUMBER_SEQUENCE_WIDTH:]
    return int(tail) if tail.isdigit() else None


def format_teacher_number(serial, branch):
    """``(1, 2)`` -> ``'2011020001'`` (the stored, searchable form)."""
    if branch is None:
        raise ValueError('A teacher number needs its institution number.')
    return (
        f'{TEACHER_NUMBER_YEAR_PREFIX}{int(branch):0{TEACHER_NUMBER_BRANCH_WIDTH}d}'
        f'{int(serial):0{TEACHER_NUMBER_SEQUENCE_WIDTH}d}'
    )


def display_teacher_number(teacher_number):
    """``2011020001`` -> ``2011 02 0001`` for screens and printed sheets."""
    text = str(teacher_number or '').strip()
    if not text:
        return ''
    branch = teacher_number_branch(text)
    serial = teacher_number_serial(text)
    if branch is None or serial is None:
        return text
    return (
        f'{TEACHER_NUMBER_YEAR_PREFIX} {branch:0{TEACHER_NUMBER_BRANCH_WIDTH}d} '
        f'{serial:0{TEACHER_NUMBER_SEQUENCE_WIDTH}d}'
    )


def normalize_teacher_number(value, branch=None):
    """Turn what a clerk actually types into the stored teacher number.

    ``'2011 02 0001'``, ``'2011-02-0001'``, ``'2011020001'`` and the Bangla
    digits ``'২০১১০২০০০১'`` all become ``'2011020001'``. A serial on its own
    (``'0001'``) is accepted when ``branch`` is known — that is what the assign
    screen passes, because the clerk saw the number on the branch's own sheet.

    Anything that is not a teacher number comes back unchanged, so the form can
    say "no teacher with this number" instead of silently storing nonsense.
    """
    text = str(value or '').strip().translate(_BANGLA_DIGIT_TABLE)
    compact = _CONTACT_SEPARATORS.sub('', text)
    if not compact.isdigit():
        return text
    full_width = TEACHER_NUMBER_BRANCH_WIDTH + TEACHER_NUMBER_SEQUENCE_WIDTH
    if compact.startswith(TEACHER_NUMBER_YEAR_PREFIX):
        tail = compact[len(TEACHER_NUMBER_YEAR_PREFIX):]
        if len(tail) == full_width and tail.isdigit():
            return (
                f'{TEACHER_NUMBER_YEAR_PREFIX}'
                f'{int(tail[:TEACHER_NUMBER_BRANCH_WIDTH]):0{TEACHER_NUMBER_BRANCH_WIDTH}d}'
                f'{int(tail[TEACHER_NUMBER_BRANCH_WIDTH:]):0{TEACHER_NUMBER_SEQUENCE_WIDTH}d}'
            )
        # '2011' + a serial only: the branch is known from the screen.
        if branch is not None and 1 <= len(tail) <= TEACHER_NUMBER_SEQUENCE_WIDTH:
            return format_teacher_number(int(tail), branch)
        return text
    # '02 0001' — branch + serial, the way a clerk quotes it out loud.
    if branch is None and len(compact) == full_width:
        return (
            f'{TEACHER_NUMBER_YEAR_PREFIX}'
            f'{int(compact[:TEACHER_NUMBER_BRANCH_WIDTH]):0{TEACHER_NUMBER_BRANCH_WIDTH}d}'
            f'{int(compact[TEACHER_NUMBER_BRANCH_WIDTH:]):0{TEACHER_NUMBER_SEQUENCE_WIDTH}d}'
        )
    # '1' / '0001' — only the serial; needs the branch.
    if branch is not None and 1 <= len(compact) <= TEACHER_NUMBER_SEQUENCE_WIDTH:
        return format_teacher_number(int(compact), branch)
    return text


def current_academic_session(today=None):
    """The running session label, e.g. ``'2026-2027'``.

    A session is named after the year it starts in; the school's year opens in
    July, so January–June still belong to the session that began last year.
    """
    today = today or timezone.localdate()
    start = today.year if today.month >= 7 else today.year - 1
    return f'{start}-{start + 1}'


def teacher_number_scopes():
    """Every teacher counter scope in use (``'TEACHER-01'``, ``'TEACHER-02'``…)."""
    scopes = set(
        DocumentSequence.objects.filter(scope__startswith=f'{TEACHER_NUMBER_SCOPE}-')
        .values_list('scope', flat=True)
    )
    for branch in (
        Institution.objects.filter(number__isnull=False)
        .values_list('number', flat=True)
    ):
        scopes.add(f'{TEACHER_NUMBER_SCOPE}-{branch:02d}')
    return sorted(scopes)


def next_teacher_number(institution=None):
    """Allocate the next teacher number for ``institution``'s branch.

    The serial belongs to one branch and starts again at 1 there, so School 2's
    first teacher is ``2011 02 0001`` no matter how many teachers College 1 has
    already numbered. The counter never goes backwards: the number is printed on
    ID cards, salary sheets and signature sheets, so it must never be handed out
    twice — a retired employee's number stays spent. ``seed`` lifts a brand-new
    counter to the highest serial already stored *for that branch*, so numbers
    typed in by hand before the counter existed are respected.
    """
    branch = getattr(institution, 'number', None)
    if branch is None:
        raise ValueError(
            'Give the institution its number first — teacher numbers carry it.'
        )
    scope = f'{TEACHER_NUMBER_SCOPE}-{branch:02d}'
    highest = 0
    for value in Employee.objects.filter(
        teacher_no__isnull=False, institution__number=branch
    ).exclude(teacher_no='').values_list('teacher_no', flat=True):
        serial = teacher_number_serial(value)
        if serial and serial > highest:
            highest = serial
    return format_teacher_number(
        next_document_sequence_number(scope, seed=highest), branch
    )


class Employee(models.Model):
    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('RESIGNED', 'Resigned'),
        ('DEMOTED', 'Demoted'),
        ('OSD', 'OSD'),
    ]

    name = models.CharField(max_length=100)
    designation = models.CharField(max_length=100)
    department = models.CharField(max_length=100, blank=True)
    institution = models.ForeignKey(Institution, on_delete=models.PROTECT, null=True, blank=True)
    join_date = models.DateField()
    contact_no = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='ACTIVE')
    # The login a teacher uses. One employee has at most one account, and the
    # account may belong to only one employee — that link is what decides which
    # classes and marks the person may open once they sign in as a Teacher.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='employee_profile',
        verbose_name='Login account',
        help_text='Give a teacher a login so they can enter marks and check the '
                  'correction applications filed about their own classes.',
    )
    teacher_no = models.CharField(
        max_length=20, unique=True, blank=True, null=True, verbose_name='Teacher number',
        help_text=(
            'Founding year (2011) + the institution number + that branch\'s own '
            'serial, e.g. 2011 02 0001 for School 2\'s first teacher. Left blank, '
            'the next free number for the employee\'s institution is allocated on save.'
        ),
    )

    @staticmethod
    def is_teacher_designation(designation):
        """Teaching staff only: 'Assistant Teacher', 'Senior Teacher'… not
        'Aya', 'Caretaker' or 'Accountant'. Used to scope the teacher-number
        pickers so a clerk never has to scroll through every employee."""
        return 'teacher' in str(designation or '').lower()

    @property
    def is_teacher(self):
        return self.is_teacher_designation(self.designation)

    @property
    def teacher_no_display(self):
        return display_teacher_number(self.teacher_no)

    @property
    def has_teacher_no(self):
        return bool(self.teacher_no)

    def save(self, *args, **kwargs):
        # A number is allocated the first time a row is written without one —
        # an existing number (typed by hand or auto) is never re-allocated.
        # Only teaching staff get one automatically: the owner's rule is that
        # the teacher-number pickers hold teachers, not every employee.
        update_fields = kwargs.get('update_fields')
        may_number = update_fields is None or 'teacher_no' in update_fields
        if not self.teacher_no and may_number:
            if self.is_teacher and self.institution_id and self.institution.number:
                self.teacher_no = next_teacher_number(self.institution)
            elif self.is_teacher:
                # The branch number is granted on save, so ask the stored row
                # (a teacher added together with a brand-new institution).
                stored = (
                    Institution.objects.filter(pk=self.institution_id).first()
                    if self.institution_id else None
                )
                if stored is not None and stored.number:
                    self.teacher_no = next_teacher_number(stored)
                # No number yet (a teacher with no institution, or a branch
                # that still has no number): stay unnumbered rather than
                # inventing a number the register cannot explain.
            else:
                # Every non-teaching employee shares "no number", and a unique
                # text column allows only one empty string, so store NULL (the
                # attribute stays '' for templates and comparisons).
                self.teacher_no = None
        try:
            super().save(*args, **kwargs)
        finally:
            if self.teacher_no is None:
                self.teacher_no = ''

    def __str__(self):
        number = f" [{self.teacher_no_display}]" if self.teacher_no else ''
        return f"{self.name} - {self.designation} ({self.get_status_display()}){number}"


class EmployeeStatusLog(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='status_logs')
    old_status = models.CharField(max_length=10, choices=Employee.STATUS_CHOICES)
    new_status = models.CharField(max_length=10, choices=Employee.STATUS_CHOICES)
    reason = models.TextField(blank=True)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-changed_at']

    def __str__(self):
        return f"{self.employee.name}: {self.old_status} -> {self.new_status} on {self.changed_at:%Y-%m-%d}"


class AttendanceRecord(models.Model):
    STATUS_CHOICES = [
        ('P', 'Present'),
        ('A', 'Absent'),
        ('L', 'Late'),
        ('H', 'Holiday'),
    ]

    institution = models.ForeignKey(Institution, on_delete=models.CASCADE, related_name='attendance_records')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='attendance_records', null=True, blank=True)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='attendance_records', null=True, blank=True)
    date = models.DateField()
    status = models.CharField(max_length=1, choices=STATUS_CHOICES, default='P')
    remarks = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='attendance_records_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['institution', 'student', 'date'],
                name='unique_student_attendance_per_day',
                condition=models.Q(student__isnull=False),
            ),
            models.UniqueConstraint(
                fields=['institution', 'employee', 'date'],
                name='unique_employee_attendance_per_day',
                condition=models.Q(employee__isnull=False),
            ),
        ]

    def __str__(self):
        target = self.student or self.employee
        target_name = target.name if target else 'Unknown'
        return f"{target_name} - {self.date} - {self.get_status_display()}"


class MoneyReceipt(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='money_receipts')
    receipt_no = models.CharField(max_length=30, unique=True)
    purpose = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='money_receipts_created')

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f"{self.receipt_no} - {self.student.name} - {self.amount}"


class Voucher(models.Model):
    STATUS_CHOICES = [('PAID', 'Paid'), ('UNPAID', 'Unpaid')]
    purpose = models.CharField(max_length=150)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='UNPAID')
    # Per-institution isolation (D-3). Nullable so legacy/unalphabetised rows can
    # exist (and are hidden from a scoped clerk); a scoped clerk may only create
    # vouchers for their own institution. Admin/staff see everything.
    institution = models.ForeignKey(
        Institution, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='vouchers',
    )
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='vouchers_created')

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f"{self.purpose} - {self.amount} ({self.get_status_display()})"


class SalarySheet(models.Model):
    STATUS_CHOICES = [('PAID', 'Paid'), ('UNPAID', 'Unpaid')]
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='salary_sheets')
    month = models.CharField(max_length=20, help_text='e.g. January 2026')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='UNPAID')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='salary_sheets_created')
    # EM-03 closed-period control: a locked sheet is the payroll record for a
    # month that has been finalised. It stays readable/exportable, but the
    # amount/status/date can no longer be edited or deleted until it is unlocked
    # (an audited action). Locking is deliberately separate from PAID: a sheet
    # can be paid and still open for a late correction, and an unpaid sheet can
    # be locked when the month closes.
    locked_at = models.DateTimeField(null=True, blank=True)
    locked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='salary_sheets_locked',
    )
    lock_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['employee', 'month'], name='unique_employee_salary_month')]
        ordering = ['-date', '-id']

    @property
    def is_locked(self):
        return self.locked_at is not None

    def __str__(self):
        suffix = ' (locked)' if self.is_locked else ''
        return f"{self.employee.name} - {self.month} - {self.amount} ({self.get_status_display()}){suffix}"


class TeacherAssignment(models.Model):
    """Teacher ↔ class/section/subject registry (EM-01).

    One row says: this employee teaches this subject to this class/section in
    this session. Rows are never hard-deleted by the UI; an assignment is
    deactivated (``is_active=False``) so the history of who taught what stays
    auditable. The database enforces one *active* row per
    institution+employee+class+section+subject+session.
    """
    institution = models.ForeignKey(Institution, on_delete=models.CASCADE, related_name='teacher_assignments')
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='teacher_assignments')
    admission_class = models.CharField(max_length=10, help_text="e.g. 9, 10, 11, 12")
    section = models.CharField(max_length=10, blank=True, help_text='Leave blank for a class-wide assignment.')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='teacher_assignments')
    session = models.CharField(max_length=20, help_text='e.g. 2026-2027')
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='teacher_assignments_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['admission_class', 'section', 'subject__name', 'employee__name']
        constraints = [
            models.UniqueConstraint(
                fields=['institution', 'employee', 'admission_class', 'section', 'subject', 'session'],
                condition=models.Q(is_active=True),
                name='unique_active_teacher_assignment',
            ),
        ]
        indexes = [
            models.Index(fields=['institution', 'admission_class', 'section'], name='teacher_assign_class_idx'),
            models.Index(fields=['employee', 'is_active'], name='teacher_assign_emp_idx'),
        ]

    def clean(self):
        errors = {}
        if self.institution_id and self.employee_id:
            employee = self.employee
            if employee.institution_id and employee.institution_id != self.institution_id:
                errors['employee'] = 'The employee must belong to the selected institution.'
        if self.institution_id and self.admission_class:
            classes = [
                label.strip()
                for label in (self.institution.classes or '').split(',')
                if label.strip()
            ]
            if classes and self.admission_class not in classes:
                errors['admission_class'] = (
                    'Class must be one of the institution classes: %s.' % ', '.join(classes)
                )
        if self.institution_id and self.admission_class and self.subject_id:
            requirements = SubjectRequirement.objects.filter(
                institution=self.institution,
                admission_class=self.admission_class,
            )
            if requirements.exists() and not requirements.filter(subject_id=self.subject_id).exists():
                errors['subject'] = (
                    'This subject is not part of the curriculum for class '
                    '%s in this institution.' % self.admission_class
                )
        if not (self.session or '').strip():
            errors['session'] = 'Session is required.'
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        scope = self.section or 'All sections'
        return f"{self.employee.name} — Class {self.admission_class} ({scope}) — {self.subject.name} [{self.session}]"


class Fee(models.Model):
    """Class-wise fee schedule (P1-2).

    One row = the fee amount for a specific Institution + Class + purpose
    (e.g. 'Admission Fee', 'Monthly Tuition'). Used to pre-fill and sanity-check
    the amount in the admission payment approval flow. If no row exists for a
    class, the flow behaves exactly as before (free-form amount).
    """
    institution = models.ForeignKey(Institution, on_delete=models.CASCADE, related_name='fees')
    admission_class = models.CharField(max_length=10)
    purpose = models.CharField(max_length=100, default='Admission Fee')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='fees_created',
    )

    class Meta:
        ordering = ['institution', 'admission_class', 'purpose']
        constraints = [
            models.UniqueConstraint(
                fields=['institution', 'admission_class', 'purpose'],
                name='unique_fee_institution_class_purpose',
            ),
        ]

    def __str__(self):
        return f"{self.institution} / Class {self.admission_class} / {self.purpose} — {self.amount}"


def default_developer_name():
    return settings.DEVELOPER_NAME


def default_copyright_holder():
    return settings.COPYRIGHT_HOLDER


class SiteBranding(models.Model):
    """One-row table: developer credit and copyright holder shown site-wide.

    Edited by a super admin in the Django admin ("Site branding"). The row is
    always pk=1, so there can never be two of them.
    """
    developer_name = models.CharField(max_length=100, default=default_developer_name)
    copyright_holder = models.CharField(max_length=100, default=default_copyright_holder)

    class Meta:
        verbose_name = 'Site branding'
        verbose_name_plural = 'Site branding'

    def __str__(self):
        return 'Site branding'

    def save(self, *args, **kwargs):
        self.pk = 1
        self.developer_name = (self.developer_name or '').strip()
        self.copyright_holder = (self.copyright_holder or '').strip()
        super().save(*args, **kwargs)

    @classmethod
    def current(cls):
        """Return (developer_name, copyright_holder), falling back to settings."""
        row = cls.objects.filter(pk=1).first()
        developer = (row.developer_name if row else '') or settings.DEVELOPER_NAME
        holder = (row.copyright_holder if row else '') or settings.COPYRIGHT_HOLDER
        return developer, holder


class RateLimitCacheEntry(models.Model):
    """Storage table for the database cache used by the rate-limit counters.

    It has exactly the columns Django's DatabaseCache expects and is only read
    and written by that cache backend (RATE_LIMIT_CACHE=db). It exists as a
    model so a normal `migrate` creates it; nothing else touches it.
    """
    cache_key = models.CharField(max_length=255, primary_key=True)
    value = models.TextField()
    expires = models.DateTimeField(db_index=True)

    class Meta:
        db_table = 'django_cache'
        default_permissions = ()


class StudentPhotoDeletionJob(models.Model):
    """Durable outbox entry for deleting a photo after its DB reference clears.

    This intentionally stores only a storage alias and object name, not a
    Student foreign key: hard purge must not cascade the retry record away.
    """
    storage_alias = models.CharField(max_length=100, default='default')
    name = models.CharField(max_length=512)
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    # Keep only an exception class name; backend errors can contain object keys
    # or credentials and must not be persisted or printed.
    last_error_type = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['next_attempt_at', 'pk']
        indexes = [
            models.Index(
                fields=['next_attempt_at', 'id'],
                name='student_photo_del_due',
            ),
        ]
        default_permissions = ()


class SignupRequest(models.Model):
    """An inactive login awaiting an administrator's explicit decision."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    institution = models.ForeignKey(Institution, on_delete=models.PROTECT)
    full_name = models.CharField(max_length=100)
    department = models.CharField(max_length=30, choices=InstitutionAccess.DEPARTMENT_CHOICES)
    designation = models.CharField(max_length=100)
    contact_no = models.CharField(max_length=20)
    join_date = models.DateField()
    status = models.CharField(max_length=10, default='PENDING', choices=[
        ('PENDING', 'Pending'), ('APPROVED', 'Approved'), ('REJECTED', 'Rejected'),
    ])
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name='reviewed_signups')

    class Meta:
        ordering = ['-created_at', '-pk']


# ---------------- Notice Board (নোটিশ বোর্ড) --------------------------------

class Notice(models.Model):
    """A dated notice shown on the dashboard and the notice-board list.

    Institution-scoped the same way vouchers are (nullable institution = a
    system/legacy row that only admin/staff can see; a scoped clerk both
    creates and reads rows bound to their own institutions).
    """
    AUDIENCE_CHOICES = [
        ('ALL', 'Everyone'),
        ('STAFF', 'Staff & Teachers'),
        ('STUDENTS', 'Students'),
    ]

    institution = models.ForeignKey(
        Institution, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='notices',
    )
    title = models.CharField(max_length=150)
    body = models.TextField()
    audience = models.CharField(max_length=10, choices=AUDIENCE_CHOICES, default='ALL')
    for_class = models.CharField(
        max_length=10, blank=True,
        help_text='Class this notice applies to (leave blank for all classes).',
    )
    publish_on = models.DateField(default=timezone.localdate)
    expires_on = models.DateField(
        null=True, blank=True,
        help_text='Last day the notice stays visible (leave blank for no expiry).',
    )
    is_published = models.BooleanField(
        default=True,
        help_text='Unpublished notices are drafts — they never appear on the board.',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='notices_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-publish_on', '-pk']

    @property
    def is_active(self):
        """Published, started, and not yet expired as of today."""
        today = timezone.localdate()
        if not self.is_published or self.publish_on > today:
            return False
        if self.expires_on is not None and self.expires_on < today:
            return False
        return True

    def __str__(self):
        return self.title


# ---------------- SMS: templates, composer, log -----------------------------

class SmsTemplate(models.Model):
    """Reusable SMS text (fee reminder, absence note, …).

    Templates only store wording — no gateway is involved. See ``SmsMessage``
    for the composed-message log.
    """
    institution = models.ForeignKey(
        Institution, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='sms_templates',
    )
    name = models.CharField(max_length=100)
    body = models.TextField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='sms_templates_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['institution', 'name'],
                name='unique_sms_template_name_per_institution',
            ),
        ]

    def __str__(self):
        return self.name


class SmsMessage(models.Model):
    """One composed SMS broadcast, recorded for the log.

    There is deliberately no gateway call: the system has no SMS provider
    configured yet, so composing a message records who it would go to (the
    guardian numbers of the chosen class), the exact text, and the author.
    When a provider is chosen later, sending can replay these rows instead of
    inventing a second log.
    """
    STATUS_CHOICES = [
        ('PREPARED', 'Prepared (gateway pending)'),
    ]

    institution = models.ForeignKey(
        Institution, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='sms_messages',
    )
    title = models.CharField(max_length=150, blank=True)
    body = models.TextField()
    audience_label = models.CharField(
        max_length=200,
        help_text='Human-readable recipient summary, e.g. "Class 5 — section A (23 numbers)".',
    )
    recipient_numbers = models.TextField(
        help_text='Newline-separated phone numbers the message is addressed to.',
    )
    recipient_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PREPARED')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='sms_messages_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']

    def __str__(self):
        label = self.title or self.body[:40]
        return f'{label} ({self.recipient_count} numbers)'


# ---------------- Class routine (রুটিন) ------------------------------------

class ClassRoutine(models.Model):
    """One period slot of the weekly class timetable.

    The grid page renders institution+class+section rows as days × periods;
    the unique constraint keeps a single occupant per slot.
    """
    DAY_CHOICES = [
        ('SAT', 'Saturday'),
        ('SUN', 'Sunday'),
        ('MON', 'Monday'),
        ('TUE', 'Tuesday'),
        ('WED', 'Wednesday'),
        ('THU', 'Thursday'),
        ('FRI', 'Friday'),
    ]
    # Display order for the grid columns (Bangladeshi school week: Sat–Thu).
    DAY_ORDER = ['SAT', 'SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI']

    institution = models.ForeignKey(
        Institution, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='class_routines',
    )
    admission_class = models.CharField(max_length=10)
    section = models.CharField(max_length=5, blank=True)
    day = models.CharField(max_length=3, choices=DAY_CHOICES)
    period = models.PositiveSmallIntegerField()
    subject = models.ForeignKey(
        Subject, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='class_routines',
    )
    teacher = models.ForeignKey(
        Employee, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='class_routines',
    )
    room = models.CharField(max_length=50, blank=True)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='class_routines_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['admission_class', 'section', 'day', 'period']
        constraints = [
            models.UniqueConstraint(
                fields=['institution', 'admission_class', 'section', 'day', 'period'],
                name='unique_class_routine_slot',
            ),
        ]

    def __str__(self):
        return (
            f'Class {self.admission_class}{("-" + self.section) if self.section else ""} '
            f'{self.get_day_display()} P{self.period}'
        )


# ---------------- Lesson plan (পাঠ-সংকল্প) ----------------------------------

class LessonPlan(models.Model):
    """A teacher's dated lesson plan and its approval workflow.

    DRAFT → SUBMITTED (teacher) → APPROVED / REJECTED (office). Teachers may
    only touch their own rows; the office department decides.
    """
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('SUBMITTED', 'Submitted'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    institution = models.ForeignKey(
        Institution, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='lesson_plans',
    )
    teacher = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name='lesson_plans',
    )
    lesson_date = models.DateField()
    admission_class = models.CharField(max_length=10)
    section = models.CharField(max_length=5, blank=True)
    subject = models.ForeignKey(
        Subject, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='lesson_plans',
    )
    topic = models.CharField(max_length=200)
    details = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='DRAFT')
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='lesson_plans_decided',
    )
    decision_reason = models.CharField(max_length=250, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='lesson_plans_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-lesson_date', '-pk']

    @property
    def is_editable(self):
        """Only an un-decided plan can still be edited or withdrawn."""
        return self.status in ('DRAFT', 'SUBMITTED', 'REJECTED')

    def __str__(self):
        return (
            f'{self.topic} — Class {self.admission_class} '
            f'({self.lesson_date}, {self.get_status_display()})'
        )
