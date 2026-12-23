import re
from decimal import Decimal

from django import forms
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db.models import F, Q
from django.utils import timezone
from .models import (
    Student, Subject, SubjectRequirement, TransferCertificate, Certificate,
    Institution, InstitutionAccess,
    Exam, SeatPlan,
    Employee, MoneyReceipt, Voucher, SalarySheet, AttendanceRecord,
    AdmissionApplication, SectionCapacity, TeacherAssignment,
    MarkCorrectionRequest, MARK_PARTS,
    Notice, SmsTemplate, ClassRoutine, LessonPlan,
    RELIGION_CHOICES, student_religion,
    normalize_guardian_contact, validate_guardian_contact,
    current_academic_session, display_teacher_number, normalize_teacher_number,
)
from .result_utils import class_filter_variants

# Largest value that fits the money columns (max_digits=10, decimal_places=2).
_MONEY_MAX = Decimal('99999999.99')


def _money_field_validators():
    """Server-side bounds for every money field (SEC-7).

    The HTML ``min="0"``/``max`` attributes are client-side only, so a
    hand-crafted POST could store a negative or absurd amount. These validators
    reject anything outside 0 .. 99999999.99 on the server.
    """
    return [MinValueValidator(Decimal('0')), MaxValueValidator(_MONEY_MAX)]


def _allowed_institution_ids(user):
    """Institution ids a non-admin user may write, or ``None`` if unrestricted.

    Mirrors the read-scope rule in ``views``: admin/staff, and users with no
    active ``InstitutionAccess`` row (the test-suite fallback), are unrestricted
    (``None``). A clerk holding one or more active rows is bounded to those
    institutions. Passing ``None`` (e.g. the unauthenticated public admission
    form) is unrestricted too.
    """
    if user is None or user.is_superuser or user.is_staff:
        return None
    ids = set(
        InstitutionAccess.objects.filter(user=user, is_active=True)
        .values_list('institution_id', flat=True)
    )
    return ids or None


def _linkable_login_accounts(instance, allowed_institution_ids):
    """Logins that may still be attached to this employee record.

    A login already linked to a different employee is excluded (the OneToOne
    would refuse it anyway), and a clerk is only offered accounts that already
    hold access to one of their institutions — or that hold no access at all,
    since a brand-new login is granted its row on first sign-in.
    """
    from django.contrib.auth import get_user_model

    User = get_user_model()
    linked = Employee.objects.filter(user__isnull=False)
    if instance is not None and instance.pk:
        linked = linked.exclude(pk=instance.pk)
    accounts = User.objects.exclude(pk__in=linked.values('user_id')).order_by('username')
    if allowed_institution_ids is not None:
        allowed_ids = set(allowed_institution_ids)
        shared = set(
            InstitutionAccess.objects.filter(
                user__isnull=False, is_active=True, institution_id__in=allowed_ids
            ).values_list('user_id', flat=True)
        )
        with_access = set(
            InstitutionAccess.objects.filter(user__isnull=False)
            .values_list('user_id', flat=True)
        )
        accounts = accounts.filter(Q(pk__in=shared) | ~Q(pk__in=with_access))
    return accounts


def _user_allowed_institution(user, institution):
    """True when a user may write to ``institution`` (unrestricted for None)."""
    allowed_ids = _allowed_institution_ids(user)
    if allowed_ids is None:
        return True
    return institution is not None and institution.pk in allowed_ids


def _setup_religion_field(form, field):
    """Turn a religion CharField into the Islam/Hindu dropdown.

    The school has Muslim and Hindu students only, and the religion drives
    which religion paper the student sits, so the value must be one of the two.
    A legacy free-text value ('Muslim', 'হিন্দু'…) is normalised rather than
    rejected, and anything unknown — including blank — defaults to Islam.

    ``form.initial`` is normalised too: on an edit it holds the raw database
    value, which would otherwise render no selection at all.
    """
    field.widget = forms.Select(attrs={'class': 'form-select'}, choices=list(RELIGION_CHOICES))
    field.required = False
    form.initial['religion'] = student_religion(form.initial.get('religion', ''))


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        # The single primary contact is guardian_contact_no (required); the
        # legacy contact_no column was removed in migration 0040, so there is
        # exactly one contact input on this form.
        exclude = ['form_no', 'student_id']
        labels = {
            'admission_class': 'Class',
            'section': 'Section',
            'guardian_contact_no': 'Guardian Contact Number',
        }
        widgets = {
            'institution': forms.Select(attrs={'class': 'form-select'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'admission_class': forms.Select(attrs={'class': 'form-select'}, choices=[]),
            'section': forms.TextInput(attrs={'class': 'form-control'}),
            'admission_year': forms.NumberInput(attrs={'class': 'form-control'}),
            'roll_no': forms.NumberInput(attrs={'class': 'form-control'}),
            'gender': forms.Select(attrs={'class': 'form-select'}),
            'religion': forms.Select(attrs={'class': 'form-select'}),
            'father_name': forms.TextInput(attrs={'class': 'form-control'}),
            'guardian_contact_no': forms.TextInput(attrs={
                'class': 'form-control', 'inputmode': 'tel',
                'placeholder': 'e.g. 01812345678',
            }),
            'group': forms.Select(attrs={'class': 'form-select'}),
            'photo': forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.allowed_institution_ids = _allowed_institution_ids(user)
        if self.allowed_institution_ids is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=self.allowed_institution_ids
            )
        self.fields['admission_class'].label = 'Class'
        self.fields['section'].label = 'Section'
        _setup_religion_field(self, self.fields['religion'])
        admission_class = ''
        if self.instance and self.instance.pk:
            admission_class = str(self.instance.admission_class)
        elif self.data.get('admission_class'):
            admission_class = str(self.data.get('admission_class'))
        self.apply_group_rules(admission_class)

    def clean_institution(self):
        """Reject an institution the user has no write access to, even when the
        dropdown was bypassed in a hand-crafted POST."""
        institution = self.cleaned_data.get('institution')
        if institution is None:
            return institution
        if self.allowed_institution_ids is not None:
            if institution.pk not in self.allowed_institution_ids:
                raise forms.ValidationError(
                    'Select an institution you have access to.'
                )
        return institution

    def clean_religion(self):
        """Always store one of the two dropdown values, even when the POST was
        hand-crafted with something else."""
        return student_religion(self.cleaned_data.get('religion'))

    def clean_guardian_contact_no(self):
        """The guardian contact number is the single primary contact. Normalise
        it (trim, Bangla digits -> ASCII, drop spaces/dashes, +880 -> 0) and
        reject anything that is not then an 11-digit Bangladeshi mobile; the
        leading zero is kept because the value is stored as text."""
        value = normalize_guardian_contact(self.cleaned_data.get('guardian_contact_no'))
        validate_guardian_contact(value)
        return value

    def apply_group_rules(self, admission_class):
        """Groups belong to class 9 and above only. Below that the field is
        hidden (the template watches this flag) and nothing is offered; from
        class 9 up only Science / Business Studies / Humanities are listed and
        one of them is required."""
        group_field = self.fields['group']
        grouped = Student.class_supports_group(admission_class)
        group_field.required = grouped
        group_field.choices = [('', '-- Select Group --')] + Student.group_choices_for_class(admission_class)
        # The class is picked in the browser without a page reload, so the
        # submitted code can be one this dropdown no longer lists. Accept any
        # known group code at the field level and let clean_group() explain it
        # — a bare "select a valid choice" tells an admissions officer nothing.
        known_codes = {code for code, _ in Student.GROUP_CHOICES}
        group_field.valid_value = lambda value: str(value) in known_codes or value == ''
        if not grouped:
            # A legacy row can still carry a group in a class that has none.
            # Reset the bound value so the empty choice validates instead of
            # erroring on a code that is no longer offered.
            group_field.initial = ''
            if self.data:
                self.data = self.data.copy()
                self.data['group'] = ''
        self.grouped_class = grouped
        return grouped

    def clean_group(self):
        """Validated against the class submitted in this request, not the one
        the form was rendered with — the class dropdown is changed in the
        browser without a page reload."""
        submitted_class = self.data.get('admission_class', '')
        if self.instance and self.instance.pk and not submitted_class:
            submitted_class = self.instance.admission_class
        grouped = Student.class_supports_group(submitted_class)
        value = self.cleaned_data.get('group', '')
        if not grouped:
            return ''
        valid_codes = {code for code, _ in Student.group_choices_for_class(submitted_class)}
        if value and value not in valid_codes:
            raise forms.ValidationError('Select Science, Business Studies or Humanities.')
        return value

    def clean(self):
        cleaned_data = super().clean()
        admission_class = cleaned_data.get('admission_class')
        group = cleaned_data.get('group')

        grouped = self.apply_group_rules(admission_class)
        if grouped and not group:
            self.add_error('group', 'Group is required for classes 9, 10, 11, and 12.')
        elif not grouped and group:
            # Class 6-8 (and primary): a group makes no sense, so drop it
            # instead of rejecting an otherwise valid admission.
            cleaned_data['group'] = ''
            self.cleaned_data['group'] = ''

        institution = cleaned_data.get('institution')
        section = cleaned_data.get('section')
        if institution and admission_class and section:
            exclude_id = self.instance.pk if self.instance and self.instance.pk else None
            if not SectionCapacity.has_room(institution, admission_class, section, exclude_student_id=exclude_id):
                self.add_error('section', f'Section {section} is already at its student limit.')

        # OF-07 owner decision: a roll number already held by another active
        # student in the same class/section is rejected (the same rule as the
        # Excel import). Only checked when the roll, class, section or school
        # is being set to a new value, so editing an old record never trips
        # over a clash that predates this rule.
        roll_no = cleaned_data.get('roll_no')
        if institution and admission_class and roll_no:
            instance = self.instance if self.instance and self.instance.pk else None
            unchanged = bool(
                instance
                and instance.institution_id == institution.pk
                and str(instance.admission_class).strip() == str(admission_class).strip()
                and (instance.section or '') == (section or '')
                and instance.roll_no == roll_no
            )
            if not unchanged and Student.roll_taken(
                institution, admission_class, section or '', roll_no,
                exclude_pk=instance.pk if instance else None,
            ):
                self.add_error(
                    'roll_no',
                    f'Roll no {roll_no} is already used by another active student in this '
                    'class and section. Choose a different roll number.',
                )
        return cleaned_data


class AdmissionApplicationForm(forms.ModelForm):
    class Meta:
        model = AdmissionApplication
        # The single primary contact the office uses to reach the family is
        # guardian_contact_no; the legacy applicant_contact_no column was
        # removed in migration 0040.
        fields = [
            'institution', 'applicant_name', 'date_of_birth', 'gender', 'religion',
            'applicant_address', 'guardian_name',
            'guardian_relation', 'guardian_contact_no', 'guardian_address',
            'applicant_photo',
            'requested_class', 'requested_group', 'requested_section', 'session',
        ]
        labels = {
            'guardian_contact_no': 'Guardian Contact Number',
            'applicant_photo': 'Applicant Photo (optional)',
        }
        widgets = {
            'institution': forms.Select(attrs={'class': 'form-select'}),
            'date_of_birth': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'gender': forms.Select(attrs={'class': 'form-select'}),
            'applicant_address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'guardian_address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'applicant_photo': forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            # These three start empty and are populated by JS as
            # Institution -> Class -> Group/Section are chosen in sequence.
            'requested_class': forms.Select(choices=[('', '-- Select Institution first --')], attrs={'class': 'form-select'}),
            'requested_group': forms.Select(choices=[('', '-- Select Class first --')], attrs={'class': 'form-select'}),
            'requested_section': forms.Select(choices=[('', '-- Select Class first --')], attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.allowed_institution_ids = _allowed_institution_ids(user)
        if self.allowed_institution_ids is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=self.allowed_institution_ids
            )
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')
        _setup_religion_field(self, self.fields['religion'])

    def clean_institution(self):
        institution = self.cleaned_data.get('institution')
        if institution is None:
            return institution
        if self.allowed_institution_ids is not None:
            if institution.pk not in self.allowed_institution_ids:
                raise forms.ValidationError(
                    'Select an institution you have access to.'
                )
        return institution

    def clean_religion(self):
        """Always store one of the two dropdown values (Islam by default)."""
        return student_religion(self.cleaned_data.get('religion'))

    def clean_guardian_contact_no(self):
        """The guardian contact number is the single primary contact for the
        application. Normalise it (trim, Bangla digits -> ASCII, drop
        spaces/dashes, +880 -> 0) and reject anything that is not then an
        11-digit Bangladeshi mobile; the leading zero is kept because the
        value is stored as text."""
        value = normalize_guardian_contact(self.cleaned_data.get('guardian_contact_no'))
        validate_guardian_contact(value)
        return value

    def clean_applicant_photo(self):
        """Optional photo: max 1MB, JPG/PNG/GIF only, must be a real image."""
        photo = self.cleaned_data.get('applicant_photo')
        if photo:
            # Size cap (1 MB)
            max_size = 1 * 1024 * 1024
            if photo.size > max_size:
                raise forms.ValidationError('Photo must be under 1 MB.')
            # Type and extension check
            valid_exts = {'.jpg', '.jpeg', '.png', '.gif'}
            name = photo.name.lower()
            if not any(name.endswith(ext) for ext in valid_exts):
                raise forms.ValidationError('Only JPG, PNG or GIF images are allowed.')
            # Content-type guard
            if not photo.content_type.startswith('image/'):
                raise forms.ValidationError('Uploaded file is not a valid image.')
        return photo

    def clean(self):
        cleaned_data = super().clean()
        requested_class = cleaned_data.get('requested_class')
        requested_group = cleaned_data.get('requested_group')
        if Student.class_supports_group(requested_class):
            valid_codes = {code for code, _ in Student.group_choices_for_class(requested_class)}
            if not requested_group:
                self.add_error('requested_group', 'Group is required for classes 9, 10, 11, and 12.')
            elif requested_group not in valid_codes:
                self.add_error('requested_group', 'Select Science, Business Studies or Humanities.')
        elif requested_group:
            cleaned_data['requested_group'] = ''
            self.cleaned_data['requested_group'] = ''
        return cleaned_data


# ---- Public "check your admission status" form (OF-06) --------------------
# The applicant's two-part key: the application number from the slip plus the
# last four digits of the guardian contact number. The form itself never looks
# at the database — the view does the lookup and answers every mismatch with
# the same generic message — so nothing here can turn into an oracle.

_APPLICATION_NUMBER_SHAPE = re.compile(r'^[0-9A-F]{12}$')


def normalize_application_number(value):
    """Normalise a typed application number for lookup.

    ``AdmissionApplication.application_number`` is ``APP-`` + 12 uppercase hex
    characters (e.g. ``APP-1A2B3C4D5E6F``). A parent who types it in lowercase,
    with spaces/dashes, or without the ``APP-`` prefix still gets a match;
    anything that is not that shape is returned as typed (uppercased) so the
    lookup simply finds nothing and the generic "not found" answer is given.
    """
    cleaned = re.sub(r'[^0-9A-Za-z]', '', str(value or '')).upper()
    if cleaned.startswith('APP'):
        cleaned = cleaned[3:]
    if _APPLICATION_NUMBER_SHAPE.match(cleaned):
        return 'APP-' + cleaned
    return cleaned[:40]


class PublicAdmissionStatusForm(forms.Form):
    """Public status check: application number + guardian contact tail.

    Both fields are plain text (Bangla digits are accepted and normalised) and
    the widget hints keep the two values easy to type on a phone. Validation
    failures are never shown field-by-field on the public page: the view
    renders one generic message for every mismatch so a wrong tail, a bad
    format and an unknown application number are indistinguishable.
    """

    application_number = forms.CharField(
        max_length=40,
        label='Application Number',
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'autocomplete': 'off', 'autocapitalize': 'off',
            'spellcheck': 'false', 'placeholder': 'APP-1A2B3C4D5E6F',
        }),
    )
    contact_last4 = forms.CharField(
        max_length=4,
        label='Guardian contact number — last 4 digits',
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'autocomplete': 'off', 'inputmode': 'numeric',
            'maxlength': '4', 'pattern': '[0-9]{4}', 'placeholder': '5678',
        }),
    )

    def clean_application_number(self):
        value = normalize_application_number(self.cleaned_data.get('application_number'))
        if not value:
            raise forms.ValidationError('Enter the application number from your slip.')
        return value

    def clean_contact_last4(self):
        # Bangla digits -> ASCII, then exactly four digits.
        digits = re.sub(r'\D', '', normalize_guardian_contact(self.cleaned_data.get('contact_last4')))
        if len(digits) != 4:
            raise forms.ValidationError(
                'Enter the last 4 digits of the guardian contact number.'
            )
        return digits


class AdmissionPaymentForm(forms.ModelForm):
    class Meta:
        model = AdmissionApplication
        fields = ['payment_amount', 'payment_date', 'payment_purpose', 'account_remarks']
        widgets = {
            'payment_amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'payment_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'payment_purpose': forms.TextInput(attrs={'class': 'form-control'}),
            'account_remarks': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['payment_amount'].validators += _money_field_validators()


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ['code', 'name', 'full_marks', 'category']
        widgets = {
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'full_marks': forms.NumberInput(attrs={'class': 'form-control'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
        }


class MarkCorrectionRequestForm(forms.ModelForm):
    """File or edit a mark-correction application.

    Everything the printed sheet needs is chosen here: exam, student (narrowed
    by Institution → Class → Section, so a clerk never scrolls the whole roll),
    subject (only the ones that exam actually marks), the corrected numbers and
    the reason. The "current mark" boxes are filled in by the view from the
    register — they are displayed on the sheet as evidence of what is being
    changed, never typed by hand.
    """

    class Meta:
        model = MarkCorrectionRequest
        fields = ['institution', 'exam', 'student', 'subject', 'reason']
        widgets = {
            'institution': forms.Select(attrs={'class': 'form-select'}),
            'exam': forms.Select(attrs={'class': 'form-select'}),
            'student': forms.Select(attrs={'class': 'form-select'}),
            'subject': forms.Select(attrs={'class': 'form-select'}),
            'reason': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 3,
                'placeholder': 'e.g. CQ 3 was written correctly but left unmarked',
            }),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.allowed_institution_ids = _allowed_institution_ids(user)
        institutions = Institution.objects.all()
        if self.allowed_institution_ids is not None:
            institutions = institutions.filter(pk__in=self.allowed_institution_ids)
        self.fields['institution'].queryset = institutions.order_by('name')
        self.fields['exam'].queryset = Exam.objects.order_by('-session', 'name')
        # Narrowed step by step — Institution → Class → Section — so the whole
        # roll is never one long dropdown. It is computed from the posted data
        # (not from the view afterwards) because Django validates the choice
        # before the view could narrow it.
        students = Student.objects.filter(is_archived=False)
        if self.instance and self.instance.pk:
            students = students.filter(pk=self.instance.student_id)
        else:
            data = self.data if self.is_bound else None
            institution_id = (data or {}).get('institution') if data else None
            admission_class = ((data or {}).get('admission_class') if data else '') or ''
            section = ((data or {}).get('section') if data else '') or ''
            if institution_id:
                students = students.filter(institution_id=institution_id)
            if admission_class.strip():
                students = students.filter(
                    admission_class__in=class_filter_variants(admission_class.strip())
                )
            if section.strip():
                students = students.filter(section__iexact=section.strip())
            if not institution_id and not self.allowed_institution_ids:
                students = students.none()
        self.fields['student'].queryset = students.order_by(
            'admission_class', 'section', 'roll_no', 'name'
        )
        self.fields['subject'].queryset = Subject.objects.order_by('name')
        self.fields['reason'].required = True
        # The student/exam lists are narrowed in the view (they depend on the
        # posted Institution/Class/Section), so keep them optional here and
        # refuse in clean() with a readable message instead of "choose a valid
        # choice".
        for field in ('exam', 'student', 'subject', 'institution'):
            self.fields[field].required = False
        if self.instance and self.instance.pk:
            self.initial.setdefault('institution', self.instance.institution_id)
            self.initial.setdefault('exam', self.instance.exam_id)
            self.initial.setdefault('student', self.instance.student_id)
            self.initial.setdefault('subject', self.instance.subject_id)

    def clean(self):
        cleaned = super().clean()
        institution = cleaned.get('institution')
        exam = cleaned.get('exam')
        student = cleaned.get('student')
        subject = cleaned.get('subject')
        if self.allowed_institution_ids is not None and institution is not None:
            if institution.pk not in self.allowed_institution_ids:
                self.add_error('institution', 'Select an institution you have access to.')
        if exam is not None and institution is not None and exam.institution_id != institution.pk:
            self.add_error('exam', 'That exam belongs to another institution.')
        if student is not None and institution is not None and student.institution_id != institution.pk:
            self.add_error('student', 'That student belongs to another institution.')
        if student is not None and exam is not None:
            if str(student.admission_class) not in class_filter_variants(exam.admission_class):
                self.add_error(
                    'student',
                    f'{student.name} is in class {student.admission_class}, but '
                    f'{exam.name} is a class {exam.admission_class} exam.',
                )
        return cleaned


class SubjectRequirementForm(forms.ModelForm):
    """Assign a subject to an Institution/Class/Group. The Subjects master
    page was removed, so this form also supports creating a brand-new
    subject on the fly: pick "-- Add a new subject --" in the Subject
    dropdown and fill in the extra fields that appear below it."""

    new_subject_code = forms.CharField(
        required=False, label='New Subject Code',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. STAT'}),
    )
    new_subject_name = forms.CharField(
        required=False, label='New Subject Name',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Statistics'}),
    )
    new_subject_full_marks = forms.IntegerField(
        required=False, label='Full Marks', initial=100,
        widget=forms.NumberInput(attrs={'class': 'form-control'}),
    )
    new_subject_category = forms.ChoiceField(
        required=False, label='Category', choices=Subject.CATEGORY_CHOICES, initial='OTHER',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = SubjectRequirement
        fields = [
            'institution', 'admission_class', 'group', 'subject',
            'requirement_type', 'optional_set_key', 'condition_religion',
        ]
        widgets = {
            'institution': forms.Select(attrs={'class': 'form-select'}),
            'admission_class': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 9, 10, 11, 12'}),
            'group': forms.Select(attrs={'class': 'form-select'}),
            'subject': forms.Select(attrs={'class': 'form-select'}),
            'requirement_type': forms.Select(attrs={'class': 'form-select'}),
            'optional_set_key': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. group-a (only for Optional)'}),
            'condition_religion': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Islam (only for Conditional)'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.user = user
        self.allowed_institution_ids = _allowed_institution_ids(user)
        if self.allowed_institution_ids is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=self.allowed_institution_ids
            )
        # Creating a subject is a write to the Subject master, so the inline
        # "add a new subject" fields are only offered to a user who actually
        # holds students.add_subject. Without it the form is a plain assignment
        # form and the user is told which department creates subjects.
        self.can_add_subject = bool(
            user is not None
            and not getattr(user, 'is_anonymous', True)
            and user.has_perm('students.add_subject')
        )
        if self.can_add_subject:
            self.fields['subject'].required = False
            self.fields['subject'].empty_label = "-- Choose existing, or add a new subject below --"
        else:
            for name in ('new_subject_code', 'new_subject_name',
                         'new_subject_full_marks', 'new_subject_category'):
                self.fields.pop(name, None)
            self.fields['subject'].required = True
            self.fields['subject'].empty_label = "-- Choose a subject --"

    def clean_institution(self):
        institution = self.cleaned_data.get('institution')
        if institution is None:
            return institution
        if self.allowed_institution_ids is not None:
            if institution.pk not in self.allowed_institution_ids:
                raise forms.ValidationError(
                    'Select an institution you have access to.'
                )
        return institution

    def clean(self):
        cleaned = super().clean()
        subject = cleaned.get('subject')
        code = (cleaned.get('new_subject_code') or '').strip()
        name = (cleaned.get('new_subject_name') or '').strip()

        if not subject and not (code and name):
            if self.can_add_subject:
                raise forms.ValidationError(
                    "Choose an existing subject, or fill in both a code and name to add a new one."
                )
            raise forms.ValidationError(
                "Choose the subject to assign. New subjects are created by a user with"
                " subject-management rights (Office or Subjects department) — ask them"
                " to add it first, then assign it here."
            )
        if not subject and code and Subject.objects.filter(code__iexact=code).exists():
            self.add_error('new_subject_code', "A subject with this code already exists — pick it from the dropdown instead.")
        if not subject and name and Subject.objects.filter(name__iexact=name).exists():
            # A second "Bangla" under a different code would show up twice in
            # marks entry and on the result sheet, and nobody can tell which
            # column is which afterwards.
            existing = Subject.objects.filter(name__iexact=name).first()
            self.add_error(
                'new_subject_name',
                f'"{existing.name}" already exists as code {existing.code} — pick it from'
                ' the dropdown instead of creating a second subject with the same name.',
            )
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        if not instance.subject_id and self.cleaned_data.get('new_subject_code'):
            actor = self.user
            instance.subject = Subject.objects.create(
                code=self.cleaned_data['new_subject_code'].strip(),
                name=self.cleaned_data['new_subject_name'].strip(),
                full_marks=self.cleaned_data.get('new_subject_full_marks') or 100,
                category=self.cleaned_data.get('new_subject_category') or 'OTHER',
                # Keep the audit trail: Subject.created_by already exists and
                # was silently left empty for every inline-created subject.
                created_by=actor if getattr(actor, 'is_authenticated', False) else None,
            )
        if commit:
            instance.save()
        return instance


class DiscontinueStudentForm(forms.Form):
    reason = forms.CharField(
        required=False, label='Reason',
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
    )


class ExcelImportForm(forms.Form):
    excel_file = forms.FileField(
        label="Select Excel File (.xlsx)",
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': '.xlsx'})
    )

    def clean_excel_file(self):
        f = self.cleaned_data.get('excel_file')
        if f:
            if f.size > 10 * 1024 * 1024:
                raise forms.ValidationError('Excel file must be under 10 MB.')
            if not f.name.lower().endswith('.xlsx'):
                raise forms.ValidationError('Only .xlsx files are allowed.')
        return f


class StudentIdUpdateForm(ExcelImportForm):
    """Which class the uploaded Roll No. / ID No. sheet belongs to."""
    institution = forms.ModelChoiceField(
        queryset=Institution.objects.none(), empty_label=None,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    admission_class = forms.ChoiceField(
        label='Class', widget=forms.Select(attrs={'class': 'form-select'}),
    )
    section = forms.CharField(
        required=False, max_length=5,
        help_text='Leave blank when roll numbers do not repeat between sections.',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'All sections'}),
    )
    field_order = ['institution', 'admission_class', 'section', 'excel_file']

    def __init__(self, *args, institutions, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['institution'].queryset = institutions
        labels = {label for institution in institutions for label in institution.get_class_list()}
        self.fields['admission_class'].choices = _class_display_pairs(labels or range(1, 13))

    def clean_section(self):
        return self.cleaned_data['section'].strip()


class TransferCertificateForm(forms.ModelForm):
    class Meta:
        model = TransferCertificate
        fields = ['reason', 'remarks', 'issued_by']
        widgets = {
            'reason': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Family relocation',
            }),
            'remarks': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'issued_by': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Principal',
            }),
        }


class CertificateForm(forms.ModelForm):
    class Meta:
        model = Certificate
        fields = ['certificate_type', 'purpose', 'issued_by']
        widgets = {
            'certificate_type': forms.Select(attrs={'class': 'form-select'}),
            'purpose': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Bank account opening',
            }),
            'issued_by': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Principal',
            }),
        }


EXAM_SECTION_CHOICES = [(letter, letter) for letter in 'ABCDEFGHIJ']


def auto_exam_name(exam_type, session):
    """Exam titles are derived, never typed: "Second Term Examination-2026".

    The last four-digit group in the session is used as the year, so both
    "2026" and "2026-2027" produce "-2026".
    """
    year_matches = re.findall(r'\d{4}', session or '')
    year = year_matches[-1] if year_matches else ''
    display = dict(Exam.EXAM_TYPE_CHOICES).get(exam_type, exam_type or '')
    return f'{display} Examination-{year}' if year else f'{display} Examination'


class ExamForm(forms.ModelForm):
    """Add/Edit exam form.

    ``name`` is deliberately not a field — it is generated from the exam type
    and session by :func:`auto_exam_name` so every exam is titled consistently
    (and so the marks workflow, which looks exams up by type+session+group,
    never creates a near-duplicate under a hand-typed name).
    """
    # Class choices are filled from the selected institution's `classes` field in
    # __init__ (P1-6), so Shishu / diploma-semester classes validate server-side
    # instead of being rejected by a hard-coded 1..12 list (the JS dropdown
    # already repopulates from `institutions_data_json`).
    admission_class = forms.ChoiceField(
        choices=[(str(i), f'Class {i}') for i in range(1, 13)],
        label='Class',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    section = forms.ChoiceField(
        choices=[('', 'All sections')] + EXAM_SECTION_CHOICES,
        required=False,
        help_text='Leave on "All sections" to include every section of the class.',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    group = forms.ChoiceField(
        choices=[('', '-- Select group --')] + list(Student.GROUP_CHOICES),
        required=False,
        help_text='Only required for Class 9-10 (SSC) and Class 11-12 (HSC)',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    special_result_enabled = forms.BooleanField(
        required=False,
        label='Enable separate total-marks result',
        help_text='Show a separate English-language merit result for this special exam.',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    exam_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
    )

    # ---- Special exam (বৃত্তি পরীক্ষা / competitive test) ----
    # A special exam does not follow the register: the candidates and the
    # papers are ticked here instead of being derived from class/section/group
    # and the Subject Assignment table. See Exam.is_special.
    is_special = forms.BooleanField(
        required=False,
        label='Special exam (pick students & subjects by hand)',
        help_text='বৃত্তি পরীক্ষা বা যেকোনো বিশেষ পরীক্ষার জন্য — নিচে শিক্ষার্থী ও বিষয় টিক দিন। '
                  'ক্লাস/সেকশন/গ্রুপ দিয়ে সবাইকে ধরা হবে না, শুধু টিক দেওয়া শিক্ষার্থীরাই বসবে।',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    special_students = forms.ModelMultipleChoiceField(
        queryset=Student.objects.none(),
        required=False,
        label='Candidates',
        help_text='যারা এই পরীক্ষায় বসবে — যেকোনো ক্লাস থেকে বাছাই করা যায়।',
        widget=forms.CheckboxSelectMultiple(),
    )
    special_subjects = forms.ModelMultipleChoiceField(
        queryset=Subject.objects.all(),
        required=False,
        label='Papers',
        help_text='এই পরীক্ষায় যে বিষয়গুলোর নম্বর থাকবে। নম্বর বণ্টন (Full marks / CQ / MCQ) '
                  'Mark Evaluation-এ ক্লাস ও exam type অনুযায়ী কনফিগার করা সেটিং থেকে আসবে।',
        widget=forms.CheckboxSelectMultiple(),
    )

    # A special exam gets an optional name of its own. Two hand-picked exams
    # (a 2nd-phase test and a scholarship test) share class + exam type +
    # session, so the generated title is identical for both and the Exam List
    # shows two rows nobody can tell apart. Ordinary exams keep the generated
    # title -- see ExamForm.save.
    custom_name = forms.CharField(
        required=False,
        max_length=100,
        label='Exam name (optional)',
        help_text='খালি রাখলে পরীক্ষার নাম নিজে থেকেই তৈরি হবে '
                  '(যেমন Second Term Examination-2026)। বৃত্তি পরীক্ষার মতো '
                  'আলাদা নাম দিলে Exam List-এ দুইটা পরীক্ষা সহজে আলাদা করা যায়।',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'যেমন: বৃত্তি পরীক্ষা-২০২৭',
        }),
    )

    field_order = [
        'institution', 'admission_class', 'section', 'group', 'exam_type', 'session',
        'exam_date', 'is_published', 'is_special', 'special_result_enabled',
        'custom_name', 'special_students', 'special_subjects',
    ]

    class Meta:
        model = Exam
        fields = [
            'institution', 'admission_class', 'section', 'group', 'exam_type', 'session',
            'exam_date', 'is_published', 'is_special', 'special_result_enabled',
            'special_students', 'special_subjects',
        ]
        widgets = {
            'institution': forms.Select(attrs={'class': 'form-select'}),
            'exam_type': forms.Select(attrs={'class': 'form-select'}),
            'session': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 2026-2027'}),
            'special_result_enabled': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.allowed_institution_ids = _allowed_institution_ids(user)
        if self.allowed_institution_ids is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=self.allowed_institution_ids
            )
        self._set_class_choices()
        self._set_special_querysets()
        self._prefill_custom_name()

    def _set_special_querysets(self):
        """Offer only candidates this user may see, in register order.

        The candidate picker is a 300-row table on a real school, so it has to
        read like the Student List: class -> section -> numeric roll (students
        without a roll last) -> name. Ordering by name alone (the old
        behaviour) scattered one section's rolls across the whole list and made
        ticking fifty pupils by hand far harder than it needed to be.
        """
        students = Student.objects.filter(is_archived=False, status='ACTIVE')
        if self.allowed_institution_ids is not None:
            students = students.filter(institution_id__in=self.allowed_institution_ids)
        self.fields['special_students'].queryset = students.select_related(
            'institution'
        ).order_by(
            'institution__name', 'admission_class', 'section',
            F('roll_no').asc(nulls_last=True), 'name', 'pk',
        )

    def _get_selected_institution(self):
        """The institution this exam belongs to (bound instance or POST choice)."""
        if self.instance and self.instance.pk and self.instance.institution_id:
            return self.instance.institution
        inst_id = None
        if self.data and self.data.get('institution'):
            inst_id = self.data.get('institution')
        elif self.initial.get('institution'):
            inst_id = self.initial.get('institution')
        if not inst_id:
            return None
        try:
            return Institution.objects.filter(pk=inst_id).first()
        except (ValueError, TypeError):
            return None

    def _set_class_choices(self):
        """Populate the Class dropdown from the institution's `classes` string."""
        inst = self._get_selected_institution()
        if inst is not None:
            classes = inst.get_class_list()
        else:
            classes = [str(i) for i in range(1, 13)]
        if not classes:
            classes = [str(i) for i in range(1, 13)]
        self.fields['admission_class'].choices = [
            (c, c if not c.isdigit() else f'Class {int(c)}') for c in classes
        ]

    def _prefill_custom_name(self):
        """Show a saved special exam's own title back in the name box.

        Only when it is genuinely a custom title: an exam still carrying the
        generated name would otherwise look hand-named and freeze that title
        (changing the exam type would stop renaming it).
        """
        exam = self.instance
        if not exam or not exam.pk or not exam.is_special or not exam.name:
            return
        if exam.name != auto_exam_name(exam.exam_type, exam.session):
            self.fields['custom_name'].initial = exam.name

    def clean_custom_name(self):
        """Trim the typed title (a blank box means "generate it")."""
        return (self.cleaned_data.get('custom_name') or '').strip()

    def clean_institution(self):
        institution = self.cleaned_data.get('institution')
        if institution is None:
            return institution
        if self.allowed_institution_ids is not None:
            if institution.pk not in self.allowed_institution_ids:
                raise forms.ValidationError(
                    'Select an institution you have access to.'
                )
        return institution

    def clean(self):
        cleaned_data = super().clean()
        is_special = cleaned_data.get('is_special')
        students = cleaned_data.get('special_students')
        subjects = cleaned_data.get('special_subjects')
        institution = cleaned_data.get('institution')

        if not is_special:
            # An ordinary exam is a register — its cohort is class/section/group,
            # so a candidate list left over from an earlier edit must not stick.
            cleaned_data['special_result_enabled'] = False
            cleaned_data['special_students'] = self.fields['special_students'].queryset.none()
            cleaned_data['special_subjects'] = self.fields['special_subjects'].queryset.none()
            return cleaned_data

        if institution is None:
            self.add_error(
                'institution', 'A special exam needs an institution.'
            )
        if not students:
            self.add_error(
                'special_students', 'Tick at least one candidate for a special exam.'
            )
        if not subjects:
            self.add_error(
                'special_subjects', 'Tick at least one paper for a special exam.'
            )
        if students and institution is not None:
            outsiders = [s for s in students if s.institution_id != institution.pk]
            if outsiders:
                shown = ', '.join(str(s) for s in outsiders[:3])
                if len(outsiders) > 3:
                    shown += f' and {len(outsiders) - 3} more'
                self.add_error(
                    'special_students',
                    f'These candidates do not belong to {institution.name}: {shown}.',
                )
        # Section / group filters describe the register, not a hand-picked
        # cohort, so they must not narrow it.
        cleaned_data['section'] = ''
        cleaned_data['group'] = ''
        return cleaned_data

    def save(self, commit=True):
        exam = super().save(commit=False)
        # A special exam may carry its own title -- that is how the 2nd-phase
        # test and the scholarship test stay apart in the Exam List. An
        # ordinary exam is always named from its type + session, so the same
        # exam is never filed under two titles.
        custom_name = ''
        if exam.is_special:
            custom_name = (self.cleaned_data.get('custom_name') or '').strip()
        exam.name = custom_name or auto_exam_name(exam.exam_type, exam.session)
        if commit:
            exam.save()
            self.save_m2m()
        return exam


class ExamExcelImportForm(forms.Form):
    excel_file = forms.FileField(
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': '.xlsx'})
    )

    def clean_excel_file(self):
        f = self.cleaned_data.get('excel_file')
        if f:
            if f.size > 10 * 1024 * 1024:
                raise forms.ValidationError('Excel file must be under 10 MB.')
            if not f.name.lower().endswith('.xlsx'):
                raise forms.ValidationError('Only .xlsx files are allowed.')
        return f


class GenerateSeatPlanForm(forms.Form):
    room_config = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'form-control', 'rows': 8,
            'placeholder': 'Room 101, Indoor, 30\nGround Field, Outdoor, 100',
        }),
        help_text='One room per line: Room Name, Type (Indoor/Outdoor), Capacity.',
    )


class EmployeeForm(forms.ModelForm):
    class Meta:
        model = Employee
        fields = ['name', 'designation', 'department', 'institution', 'join_date', 'contact_no', 'user']
        widgets = {field: forms.TextInput(attrs={'class': 'form-control'}) for field in ['name', 'designation', 'department', 'contact_no']}
        widgets.update({
            'institution': forms.Select(attrs={'class': 'form-select'}),
            'join_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        })

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.allowed_institution_ids = _allowed_institution_ids(user)
        if self.allowed_institution_ids is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=self.allowed_institution_ids
            )
        # The teacher number is shown, never typed: it is allocated from the
        # locked counter on the first save of a teaching employee, so two
        # clerks adding teachers at once cannot be handed the same number.
        self.fields['teacher_no'] = forms.CharField(
            required=False,
            disabled=True,
            label='Teacher number',
            widget=forms.TextInput(attrs={'class': 'form-control'}),
            help_text=(
                'Allocated automatically for teaching staff: founding year + the '
                'institution number + that branch\'s own serial, e.g. 2011 02 0001 '
                'for the first teacher of School 2. Non-teaching employees have none.'
            ),
        )
        if self.instance and self.instance.pk and self.instance.teacher_no:
            self.initial['teacher_no'] = self.instance.teacher_no_display

        # Linking a login here is the one step that gives a teacher their own
        # account: the same field grants the Classroom scope, so the clerk who
        # adds the teacher is also the one who hands over the username.
        self.fields['user'] = forms.ModelChoiceField(
            required=False,
            label='Login account',
            queryset=_linkable_login_accounts(self.instance, self.allowed_institution_ids),
            widget=forms.Select(attrs={'class': 'form-select'}),
            help_text=(
                'Pick the login this employee signs in with. Leave empty for someone '
                'who does not use the system. Only accounts not already linked to '
                'another employee are listed.'
            ),
        )

    def clean_institution(self):
        institution = self.cleaned_data.get('institution')
        if institution is None:
            return institution
        if self.allowed_institution_ids is not None:
            if institution.pk not in self.allowed_institution_ids:
                raise forms.ValidationError(
                    'Select an institution you have access to.'
                )
        return institution


class EmployeeStatusChangeForm(forms.Form):
    new_status = forms.ChoiceField(choices=Employee.STATUS_CHOICES, widget=forms.Select(attrs={'class': 'form-select'}))
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}))


class MoneyReceiptForm(forms.ModelForm):
    class Meta:
        model = MoneyReceipt
        # receipt_no is excluded (P1-3): it is auto-generated on create and never
        # editable in the UI, so a clerk cannot repurpose/duplicate a number.
        fields = ['student', 'purpose', 'amount', 'date']
        widgets = {'student': forms.Select(attrs={'class': 'form-select'}), 'purpose': forms.TextInput(attrs={'class': 'form-control'}), 'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}), 'date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'})}

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.fields['amount'].validators += _money_field_validators()
        self.allowed_institution_ids = _allowed_institution_ids(user)
        if self.allowed_institution_ids is not None:
            self.fields['student'].queryset = Student.objects.filter(
                institution_id__in=self.allowed_institution_ids
            )

    def clean_student(self):
        student = self.cleaned_data.get('student')
        if student is None:
            return student
        if self.allowed_institution_ids is not None:
            if student.institution_id not in self.allowed_institution_ids:
                raise forms.ValidationError(
                    'Select a student from an institution you have access to.'
                )
        return student


class VoucherForm(forms.ModelForm):
    class Meta:
        model = Voucher
        fields = ['purpose', 'institution', 'amount', 'date', 'status']
        widgets = {'purpose': forms.TextInput(attrs={'class': 'form-control'}), 'institution': forms.Select(attrs={'class': 'form-select'}), 'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}), 'date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}), 'status': forms.Select(attrs={'class': 'form-select'})}

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.allowed_institution_ids = _allowed_institution_ids(user)
        if self.allowed_institution_ids is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=self.allowed_institution_ids
            )
        self.fields['amount'].validators += _money_field_validators()

    def clean_institution(self):
        institution = self.cleaned_data.get('institution')
        if institution is None:
            return institution
        if self.allowed_institution_ids is not None:
            if institution.pk not in self.allowed_institution_ids:
                raise forms.ValidationError(
                    'Select an institution you have access to.'
                )
        return institution


class SalarySheetForm(forms.ModelForm):
    class Meta:
        model = SalarySheet
        fields = ['employee', 'month', 'amount', 'date', 'status']
        widgets = {'employee': forms.Select(attrs={'class': 'form-select'}), 'month': forms.TextInput(attrs={'class': 'form-control'}), 'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}), 'date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}), 'status': forms.Select(attrs={'class': 'form-select'})}

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.fields['amount'].validators += _money_field_validators()
        self.allowed_institution_ids = _allowed_institution_ids(user)
        if self.allowed_institution_ids is not None:
            self.fields['employee'].queryset = Employee.objects.filter(
                institution_id__in=self.allowed_institution_ids
            )

    def clean_employee(self):
        employee = self.cleaned_data.get('employee')
        if employee is None:
            return employee
        if self.allowed_institution_ids is not None:
            if employee.institution_id not in self.allowed_institution_ids:
                raise forms.ValidationError(
                    'Select an employee from an institution you have access to.'
                )
        return employee


class StudentPromotionForm(forms.Form):
    from_class = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    from_section = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control'}))
    to_class = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    to_section = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control'}))
    session = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 2026-2027'}))

    def clean(self):
        cleaned_data = super().clean()
        source = (cleaned_data.get('from_class', '').strip(), cleaned_data.get('from_section', '').strip().lower())
        target = (cleaned_data.get('to_class', '').strip(), cleaned_data.get('to_section', '').strip().lower())
        if source == target:
            raise forms.ValidationError('Source and target class/section must be different.')
        return cleaned_data


class AttendanceMarkingForm(forms.ModelForm):
    """Mark attendance for a single student or employee on a specific date."""
    class Meta:
        model = AttendanceRecord
        fields = ['date', 'status', 'remarks']
        widgets = {
            'date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'remarks': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Optional notes'}),
        }


class DailyAttendanceSelectionForm(forms.Form):
    """Select date, class, and section to mark attendance for multiple students."""
    date = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        label='Attendance Date'
    )
    admission_class = forms.CharField(
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 9 or 10'}),
        label='Class'
    )
    section = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. A (optional)'}),
        label='Section'
    )
    mark_type = forms.ChoiceField(
        choices=[('STUDENT', 'Mark Student Attendance'), ('EMPLOYEE', 'Mark Employee Attendance')],
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Mark Attendance For'
    )

class AttendanceCorrectionForm(forms.Form):
    """AT-01: correct one already-marked attendance record.

    The date and the student/employee are fixed by the record; only the
    status/remarks can change, and a reason is mandatory so the AuditLog row
    explains why the register was altered.
    """
    status = forms.ChoiceField(
        choices=AttendanceRecord.STATUS_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Corrected status',
    )
    remarks = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'maxlength': 200}),
        label='Remarks',
    )
    reason = forms.CharField(
        required=True,
        max_length=200,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'maxlength': 200}),
        label='Reason for correction (required, stored in the audit log)',
    )

    def __init__(self, *args, record=None, **kwargs):
        self.record = record
        super().__init__(*args, **kwargs)
        if record is not None:
            self.initial.setdefault('status', record.status)
            self.initial.setdefault('remarks', record.remarks)

    def clean(self):
        cleaned = super().clean()
        record = self.record
        if record is not None and record.date and record.date > timezone.localdate():
            raise forms.ValidationError(
                'A future attendance date cannot be corrected. Please wait until the date has passed.'
            )
        return cleaned


class TeacherAssignmentForm(forms.ModelForm):
    """EM-01: assign one teacher to one class/section/subject for a session.

    The clerk types the **teacher number** they already know from the staff
    register — not a 200-row employee dropdown. Everything else is either
    narrowed by that choice (class → section → subject come from the
    institution's own curriculum) or defaulted (session, active), so the screen
    asks one real question and confirms the rest.
    """

    teacher_no = forms.CharField(
        label='Teacher number',
        max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'e.g. 2011 02 0001',
            'autocomplete': 'off',
            'autofocus': 'autofocus',
            'inputmode': 'numeric',
            'id': 'id_teacher_no_input',
        }),
        help_text=(
            'Type the number; the name appears under the box. Only teachers have '
            'a number. In your own branch the serial alone (0001) is enough.'
        ),
    )

    class Meta:
        model = TeacherAssignment
        fields = ['institution', 'employee', 'admission_class', 'section', 'subject', 'session', 'is_active']
        widgets = {
            'institution': forms.HiddenInput(),
            'employee': forms.HiddenInput(),
            'admission_class': forms.TextInput(attrs={
                'class': 'form-control', 'list': 'teacher-class-options', 'placeholder': 'e.g. 9',
            }),
            'section': forms.TextInput(attrs={
                'class': 'form-control', 'list': 'teacher-section-options', 'placeholder': 'e.g. A (optional)',
            }),
            'subject': forms.Select(attrs={'class': 'form-select'}),
            'session': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 2026-2027'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.allowed_institution_ids = _allowed_institution_ids(user)

        institutions = Institution.objects.all()
        if self.allowed_institution_ids is not None:
            institutions = institutions.filter(pk__in=self.allowed_institution_ids)
        self.fields['institution'].queryset = institutions.order_by('name')

        # The branch this screen belongs to. A clerk who may write only one
        # institution works in that branch, so a bare serial ("0001") is read
        # against its number and the number box can say which branch it means.
        if self.allowed_institution_ids is not None:
            self.page_institution = institutions.order_by('pk').first()
        else:
            # An unrestricted user sees every branch, so a bare serial would be
            # ambiguous — unless the system has exactly one branch.
            only_institution = list(institutions.order_by('pk')[:2])
            self.page_institution = (
                only_institution[0] if len(only_institution) == 1 else None
            )
        self.page_branch = getattr(self.page_institution, 'number', None)

        # Teachers only, and only inside the institutions the user may write.
        teachers = Employee.objects.filter(designation__icontains='teacher')
        if self.allowed_institution_ids is not None:
            teachers = teachers.filter(institution_id__in=self.allowed_institution_ids)
        self.teacher_choices = teachers.order_by('name', 'pk')
        self.fields['employee'].queryset = self.teacher_choices

        # Both are filled in from the typed number (clean_teacher_no), so the
        # hidden selects are never a required input of their own; clean() is
        # what refuses a post that resolves to nobody.
        self.fields['employee'].required = False
        # Derived from the teacher's own record: one person belongs to one
        # institution, so asking for it would be a redundant choice.
        self.fields['institution'].required = False
        self.fields['admission_class'].required = True
        self.fields['subject'].required = True
        self.fields['session'].required = True

        # A brand-new session and the (nearly always ticked) active flag are
        # defaulted; the institution arrives with the teacher's number.
        if not self.is_bound:
            self.initial.setdefault('session', current_academic_session())
            self.initial.setdefault('is_active', True)
            if self.page_institution is not None:
                self.initial.setdefault('institution', self.page_institution.pk)

        # Editing: show the number, and let the class/section pickers offer the
        # values that institution actually uses.
        if self.instance and self.instance.pk:
            employee = self.instance.employee
            self.initial.setdefault('teacher_no', display_teacher_number(employee.teacher_no))
            self.initial['institution'] = employee.institution_id

        self._apply_teacher_selection_hint()
        self._apply_institution_choices()

    # -- helpers -----------------------------------------------------------
    def _teacher_queryset_for_form(self):
        """The teacher rows this user may actually save (number first, then name)."""
        teachers = self.teacher_choices.select_related('institution')
        return teachers

    def _apply_teacher_selection_hint(self):
        """Add '2011 000 001 — Name (Designation)' to the hidden employee select.

        The select is hidden: it exists so an edit round-trip and a no-JS
        browser still submit something the server can validate. The visible
        control is the number box above.
        """
        employee_field = self.fields['employee']
        rows = list(self._teacher_queryset_for_form())
        employee_field.choices = [
            ('', '— type a teacher number —'),
            *[
                (row.pk, f'{display_teacher_number(row.teacher_no)} — {row.name} ({row.designation})'
                 if row.teacher_no else f'{row.name} ({row.designation}) — no number yet '
                 '(save the employee to allocate one)')
                for row in rows
            ],
        ]
        self.teacher_rows = rows
        if not self.is_bound and not self.initial.get('teacher_no') and self.instance and self.instance.pk:
            self.initial['teacher_no'] = display_teacher_number(self.instance.employee.teacher_no)

    def _apply_institution_choices(self):
        """Subject picker: the curriculum of the chosen class when we know it,
        otherwise every subject (the model still validates the final answer)."""
        self.fields['subject'].queryset = Subject.objects.all().order_by(
            F('display_order').asc(nulls_last=True), 'name'
        )

    def clean_teacher_no(self):
        raw = (self.cleaned_data.get('teacher_no') or '').strip()
        if not raw:
            raise forms.ValidationError('Type the teacher number.')
        number = normalize_teacher_number(raw, self.page_branch)
        teachers = self._teacher_queryset_for_form()
        match = teachers.exclude(teacher_no__isnull=True).filter(
            teacher_no__iexact=number).first()
        if match is None:
            # Accept the case where the number was typed with the school's
            # spacing ('2011 000 001') but stored compactly — handled above —
            # so this really is "no such teacher".
            branch_note = (
                f' in {self.page_institution.name}'
                if self.page_institution is not None else ''
            )
            raise forms.ValidationError(
                f'No teacher has the number "{raw}"{branch_note}. Check the staff '
                'register — numbers look like 2011 02 0001.'
            )
        if match.status != 'ACTIVE':
            raise forms.ValidationError(
                f'{match.name} is marked {match.get_status_display()} and cannot be assigned.'
            )
        self.cleaned_data['teacher_no'] = match.teacher_no
        # The number is the single source of truth: who the row is about *and*
        # which institution it belongs to both follow from it.
        self.cleaned_data['employee'] = match
        self.cleaned_data['institution'] = match.institution
        self.instance.employee = match
        self.instance.institution = match.institution
        return match.teacher_no

    def clean(self):
        cleaned = super().clean()
        # The typed number is the authority for who this row is about; a
        # tampered hidden <select> must not be able to assign somebody else.
        number = (cleaned.get('teacher_no') or '').strip()
        employee = None
        if number:
            employee = self._teacher_queryset_for_form().filter(teacher_no__iexact=number).first()
            if employee is not None:
                cleaned['employee'] = employee
                cleaned['institution'] = employee.institution
        institution = cleaned.get('institution')
        admission_class = (cleaned.get('admission_class') or '').strip()
        if not employee:
            # The number field already reported why; don't double-report.
            if 'teacher_no' not in self.errors:
                self.add_error('teacher_no', 'Type the teacher number.')
            return cleaned
        cleaned['employee'] = employee
        if institution and admission_class:
            classes = [label.strip() for label in (institution.classes or '').split(',') if label.strip()]
            # '9' and '09' are the same class (see class_filter_variants), so a
            # variant is accepted and stored as the institution's own label.
            matching_label = next(
                (label for label in classes if admission_class in class_filter_variants(label)),
                None,
            )
            if classes and matching_label is None:
                self.add_error(
                    'admission_class',
                    f'Class {admission_class} is not offered by {institution.name}. '
                    f'It has: {", ".join(classes)}.',
                )
            elif matching_label is not None:
                cleaned['admission_class'] = matching_label
        section = (cleaned.get('section') or '').strip()
        cleaned['section'] = section
        subject = cleaned.get('subject')
        # Friendly duplicate message before the database constraint fires; the
        # view still catches IntegrityError as a race-safe fallback.
        if institution and employee and admission_class and subject and cleaned.get('session'):
            duplicates = TeacherAssignment.objects.filter(
                institution=institution,
                employee=employee,
                admission_class=admission_class,
                section=section,
                subject=subject,
                session=cleaned['session'],
                is_active=True,
            )
            if self.instance and self.instance.pk:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                self.add_error(
                    'subject',
                    f'{employee.name} already teaches {subject.name} to class '
                    f'{admission_class} ({section or "all sections"}) in {cleaned["session"]}.',
                )
        return cleaned


# ---------------- Notice Board / SMS / Routine / Lesson plan ---------------

def _class_display_pairs(classes):
    """``('5', 'Class 5')`` pairs, numerically ordered when possible."""
    unique = {str(c) for c in classes if str(c)}
    ordered = sorted(
        unique,
        key=lambda c: (not c.isdigit(), int(c) if c.isdigit() else 0, c),
    )
    return [(c, c if not c.isdigit() else f'Class {int(c)}') for c in ordered]


def _institution_class_pairs(institution):
    """Class choices for a routine/lesson-plan form (institution's own list)."""
    classes = institution.get_class_list() if institution is not None else []
    if not classes:
        classes = [str(i) for i in range(1, 13)]
    return _class_display_pairs(classes)


def _resolve_form_institution(instance, data, initial):
    """The institution whose class list a bound/unbound form should show.

    Precedence mirrors ExamForm: posted value, then initial (the session's
    selected institution), then the bound instance's own institution.
    """
    value = (data or {}).get('institution') if data else None
    if not value and initial:
        value = initial.get('institution')
    if value is not None and hasattr(value, 'pk'):
        return value
    if instance is not None and instance.pk and instance.institution_id:
        return instance.institution
    if not value:
        return None
    try:
        return Institution.objects.filter(pk=value).first()
    except (ValueError, TypeError):
        return None


class NoticeForm(forms.ModelForm):
    """Create/edit a notice-board entry; scoped users pick their own branch."""

    class Meta:
        model = Notice
        fields = [
            'institution', 'title', 'body', 'audience', 'for_class',
            'publish_on', 'expires_on', 'is_published',
        ]
        widgets = {
            'institution': forms.Select(attrs={'class': 'form-select'}),
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Half-yearly exam schedule',
            }),
            'body': forms.Textarea(attrs={'class': 'form-control', 'rows': 6}),
            'audience': forms.Select(attrs={'class': 'form-select'}),
            'for_class': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. 9 (leave blank for all classes)',
            }),
            'publish_on': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'expires_on': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'is_published': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.allowed_institution_ids = _allowed_institution_ids(user)
        if self.allowed_institution_ids is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=self.allowed_institution_ids,
            )
            # A scoped clerk must bind the notice to a branch they hold — a
            # NULL-institution row would vanish from their own list.
            self.fields['institution'].required = True

    def clean(self):
        cleaned = super().clean()
        publish_on = cleaned.get('publish_on')
        expires_on = cleaned.get('expires_on')
        if publish_on and expires_on and expires_on < publish_on:
            self.add_error('expires_on', 'Expiry must be on or after the publish date.')
        return cleaned


class SmsTemplateForm(forms.ModelForm):
    """Reusable SMS wording. No gateway — templates only store text."""

    class Meta:
        model = SmsTemplate
        fields = ['institution', 'name', 'body']
        widgets = {
            'institution': forms.Select(attrs={'class': 'form-select'}),
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Fee reminder',
            }),
            'body': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 4,
                'placeholder': 'Message text the composer can start from…',
            }),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.allowed_institution_ids = _allowed_institution_ids(user)
        if self.allowed_institution_ids is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=self.allowed_institution_ids,
            )
            self.fields['institution'].required = True


class SmsComposeForm(forms.Form):
    """Pick a class, write the text, record the broadcast in the log.

    Nothing is sent — with no gateway configured the form resolves the class's
    guardian numbers and saves one ``SmsMessage`` row for the log.
    """

    institution = forms.ModelChoiceField(
        label='Institution', queryset=Institution.objects.all(), required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    template = forms.ModelChoiceField(
        label='Start from template', queryset=SmsTemplate.objects.all(),
        required=False, widget=forms.Select(attrs={'class': 'form-select'}),
    )
    title = forms.CharField(
        label='Title (for the log)', required=False, max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'placeholder': 'e.g. Exam fee reminder',
        }),
    )
    admission_class = forms.ChoiceField(
        label='Class', widget=forms.Select(attrs={'class': 'form-select'}),
    )
    section = forms.CharField(
        label='Section', required=False, max_length=5,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'placeholder': 'Blank = all sections',
        }),
    )
    body = forms.CharField(
        label='Message', widget=forms.Textarea(attrs={
            'class': 'form-control', 'rows': 5,
            'placeholder': 'Write the SMS text…',
        }),
    )

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        allowed = _allowed_institution_ids(user)
        if allowed is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=allowed,
            )
            self.fields['institution'].required = True
        template_qs = SmsTemplate.objects.all()
        students = Student.objects.filter(status='ACTIVE', is_archived=False)
        if allowed is not None:
            template_qs = template_qs.filter(institution_id__in=allowed)
            students = students.filter(institution_id__in=allowed)
        self.fields['template'].queryset = template_qs
        institution = _resolve_form_institution(None, self.data, self.initial)
        if institution is not None:
            students = students.filter(institution=institution)
        classes = students.values_list('admission_class', flat=True).distinct()
        self.fields['admission_class'].choices = [
            ('', '— select class —'),
        ] + _class_display_pairs(classes)


class ClassRoutineForm(forms.ModelForm):
    """One timetable slot: class/section/day/period + who/what teaches it."""

    class Meta:
        model = ClassRoutine
        fields = [
            'institution', 'admission_class', 'section', 'day', 'period',
            'subject', 'teacher', 'room', 'start_time', 'end_time',
        ]
        widgets = {
            'institution': forms.Select(attrs={'class': 'form-select'}),
            'admission_class': forms.Select(attrs={'class': 'form-select'}),
            'section': forms.TextInput(attrs={
                'class': 'form-control', 'placeholder': 'e.g. A (blank = all sections)',
            }),
            'day': forms.Select(attrs={'class': 'form-select'}),
            'period': forms.NumberInput(attrs={
                'class': 'form-control', 'min': '1', 'max': '30',
            }),
            'subject': forms.Select(attrs={'class': 'form-select'}),
            'teacher': forms.Select(attrs={'class': 'form-select'}),
            'room': forms.TextInput(attrs={
                'class': 'form-control', 'placeholder': 'e.g. Room 101 (optional)',
            }),
            'start_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        allowed = _allowed_institution_ids(user)
        if allowed is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=allowed,
            )
            self.fields['institution'].required = True
        institution = _resolve_form_institution(self.instance, self.data, self.initial)
        self.fields['admission_class'].choices = [
            ('', '— select class —'),
        ] + _institution_class_pairs(institution)
        teachers = Employee.objects.filter(status='ACTIVE').order_by('name')
        if allowed is not None:
            teachers = teachers.filter(institution_id__in=allowed)
        self.fields['teacher'].queryset = teachers

    def clean_period(self):
        period = self.cleaned_data.get('period')
        if period is not None and not (1 <= period <= 30):
            raise forms.ValidationError('Period must be between 1 and 30.')
        return period

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_time')
        end = cleaned.get('end_time')
        if start and end and end <= start:
            self.add_error('end_time', 'End time must be after the start time.')
        return cleaned


class LessonPlanForm(forms.ModelForm):
    """A dated lesson plan. Teachers file their own; the office assigns others.

    The teacher flow pops ``institution``/``teacher`` in the view (both are
    forced from the session/login), so this form only validates them when the
    office department is driving it.
    """

    class Meta:
        model = LessonPlan
        fields = [
            'institution', 'teacher', 'lesson_date', 'admission_class',
            'section', 'subject', 'topic', 'details',
        ]
        widgets = {
            'institution': forms.Select(attrs={'class': 'form-select'}),
            'teacher': forms.Select(attrs={'class': 'form-select'}),
            'lesson_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'admission_class': forms.Select(attrs={'class': 'form-select'}),
            'section': forms.TextInput(attrs={
                'class': 'form-control', 'placeholder': 'e.g. A (blank = all sections)',
            }),
            'subject': forms.Select(attrs={'class': 'form-select'}),
            'topic': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. গুণ ও ভাগ — অধ্যায় ৩',
            }),
            'details': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 4,
                'placeholder': 'Teaching method, materials, homework… (optional)',
            }),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        allowed = _allowed_institution_ids(user)
        if allowed is not None:
            self.fields['institution'].queryset = Institution.objects.filter(
                pk__in=allowed,
            )
            self.fields['institution'].required = True
        institution = _resolve_form_institution(self.instance, self.data, self.initial)
        self.fields['admission_class'].choices = [
            ('', '— select class —'),
        ] + _institution_class_pairs(institution)
        teachers = Employee.objects.filter(status='ACTIVE').order_by('name')
        if allowed is not None:
            teachers = teachers.filter(institution_id__in=allowed)
        self.fields['teacher'].queryset = teachers
