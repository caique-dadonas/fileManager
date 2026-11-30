"""Exclusões nunca apagam arquivos do usuário: eles vão para a lixeira.
Só os auxiliares (capas, miniaturas, prévias em .reelvault/) são apagados, pois são regeneráveis."""
from django.db.models.signals import post_delete, pre_delete
from django.dispatch import receiver

from .models import Folder, Photo, Video
from .services.files import move_to_trash


def _delete_cache(*fields):
    for field in fields:
        if field:
            field.delete(save=False)


@receiver(post_delete, sender=Video)
def video_deleted(sender, instance, **kwargs):
    _delete_cache(instance.cover)
    if instance.playback_file:  # legado
        move_to_trash(instance.playback_file.name)
    if instance.file:
        move_to_trash(instance.file.name)


@receiver(post_delete, sender=Photo)
def photo_deleted(sender, instance, **kwargs):
    _delete_cache(instance.thumbnail, instance.preview)
    if instance.file:
        move_to_trash(instance.file.name)


@receiver(pre_delete, sender=Folder)
def folder_deleting(sender, instance, **kwargs):
    # A pasta inteira vai de uma vez para a lixeira (fica restaurável como uma unidade);
    # depois os registros filhos são removidos sem encontrar arquivos para mover.
    move_to_trash(instance.rel_path)


@receiver(post_delete, sender=Folder)
def folder_deleted(sender, instance, **kwargs):
    _delete_cache(instance.cover)
