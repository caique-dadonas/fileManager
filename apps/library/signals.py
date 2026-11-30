from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Folder, Photo, Video


@receiver(post_delete, sender=Video)
def delete_video_files(sender, instance, **kwargs):
    if instance.cover:
        instance.cover.delete(save=False)
    if instance.playback_file:
        instance.playback_file.delete(save=False)
    # Arquivos da biblioteca montada (somente leitura) nunca são apagados
    if instance.file and not instance.is_library_file:
        instance.file.delete(save=False)


@receiver(post_delete, sender=Photo)
def delete_photo_files(sender, instance, **kwargs):
    for field in (instance.thumbnail, instance.preview):
        if field:
            field.delete(save=False)
    if instance.file and not instance.is_library_file:
        instance.file.delete(save=False)


@receiver(post_delete, sender=Folder)
def delete_folder_cover(sender, instance, **kwargs):
    if instance.cover:
        instance.cover.delete(save=False)
