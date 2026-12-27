"""Queue student-photo cleanup atomically with database reference changes."""
from django.conf import settings
from django.db.models.signals import post_delete, post_save, pre_save

from .models import Student
from .photo_deletion import enqueue_student_photo_deletion


def _remember_previous_photo(sender, instance, raw=False, using='default', update_fields=None, **kwargs):
    if raw or instance._state.adding:
        return
    if update_fields is not None and 'photo' not in update_fields:
        return
    current_photo = instance.photo
    if getattr(current_photo, '_committed', False) and current_photo:
        return

    instance._previous_photo_name = sender._base_manager.using(using).filter(
        pk=instance.pk,
    ).values_list('photo', flat=True).first()


def _queue_replaced_photo(sender, instance, created=False, raw=False, using='default', **kwargs):
    if raw or not hasattr(instance, '_previous_photo_name'):
        return

    old_name = instance._previous_photo_name
    new_name = instance.photo.name if instance.photo else ''
    if old_name and old_name != new_name:
        enqueue_student_photo_deletion(old_name, using=using)

    del instance._previous_photo_name


def _sync_photo_to_drive(sender, instance, created=False, raw=False, using='default', update_fields=None, **kwargs):
    """After a student is saved, mirror a new/changed photo to Google Drive.

    Runs only when Drive sync is enabled. A failed upload is swallowed by the
    helper (it logs and returns ``False``) so it can never break the request
    that saved the photo. We skip the very first create when no photo was
    attached yet, and skip when the photo field was not among the saved fields.
    """
    from django.conf import settings as _settings
    if raw or not getattr(_settings, 'GOOGLE_DRIVE_ENABLED', False):
        return
    if update_fields is not None and 'photo' not in update_fields:
        return
    photo = getattr(instance, 'photo', None)
    if not photo:
        return
    # Only sync when the photo actually changed (new upload), to avoid re-pushing
    # the same file on every unrelated edit. The helper also short-circuits when
    # a Drive link is already stored.
    if getattr(photo, '_committed', False) and instance.photo_drive_url:
        return
    from .drive_storage import sync_student_photo_to_drive
    sync_student_photo_to_drive(instance)


def _queue_hard_deleted_photo(sender, instance, using='default', **kwargs):
    """Queue the storage delete for a hard-deleted row.

    ``DELETE_MEDIA_ON_PURGE=False`` is an owner-controlled retention choice for
    audit/legal reasons, so a purge must not quietly delete the file. Photo
    replace/clear keep queueing a delete: there the database reference is gone
    by explicit user action and keeping the bytes would leak an orphan.
    """
    if not getattr(settings, 'DELETE_MEDIA_ON_PURGE', True):
        return
    if instance.photo and instance.photo.name:
        enqueue_student_photo_deletion(instance.photo.name, using=using)


pre_save.connect(
    _remember_previous_photo,
    sender=Student,
    dispatch_uid='students.remember_previous_photo',
)
post_save.connect(
    _queue_replaced_photo,
    sender=Student,
    dispatch_uid='students.queue_replaced_photo',
)
post_save.connect(
    _sync_photo_to_drive,
    sender=Student,
    dispatch_uid='students.sync_photo_to_drive',
)
post_delete.connect(
    _queue_hard_deleted_photo,
    sender=Student,
    dispatch_uid='students.queue_hard_deleted_photo',
)
