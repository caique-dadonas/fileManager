"""Migra a estrutura antiga (uploads e auxiliares em MEDIA_PATH, biblioteca em /library somente leitura)
para a nova (tudo dentro da biblioteca). Arquivos são MOVIDOS — nenhuma cópia fica para trás.

Seguro para rodar várias vezes: só age sobre registros ainda no formato antigo."""
import shutil
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.library.models import Folder, Photo, Video
from apps.library.services.files import abs_path, available_path, move_to_trash, rel

OLD_LIBRARY_PREFIX = "library/"


class Command(BaseCommand):
    help = "Move uploads/capas antigos para dentro da biblioteca (pasta Privado)."

    def handle(self, *args, **options):
        self.legacy = Path(settings.LEGACY_MEDIA_ROOT)
        self.moved = self.fixed = self.missing = 0

        for video in Video.objects.select_related("folder"):
            changed = self.migrate_main_file(video)
            changed |= self.migrate_cache(video, "cover")
            changed |= self.migrate_playback(video)
            if changed:
                video.save()
        for photo in Photo.objects.select_related("folder"):
            changed = self.migrate_main_file(photo)
            changed |= self.migrate_cache(photo, "thumbnail")
            changed |= self.migrate_cache(photo, "preview")
            if changed:
                photo.save()
        for folder in Folder.objects.all():
            if self.migrate_cache(folder, "cover"):
                folder.save()
            abs_path(folder.rel_path).mkdir(parents=True, exist_ok=True)

        if self.moved or self.fixed or self.missing:
            self.stdout.write(self.style.SUCCESS(
                f"Migração: {self.moved} arquivo(s) movido(s) para a biblioteca, "
                f"{self.fixed} caminho(s) ajustado(s), {self.missing} não encontrado(s)."
            ))
        self.cleanup_legacy()

    # ------------------------------------------------------------ helpers
    def _move_from_legacy(self, legacy_name, dest):
        src = self.legacy / legacy_name
        if not src.is_file():
            return None
        dest = available_path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))  # entre discos: copia e apaga o original
        self.moved += 1
        return dest

    def migrate_main_file(self, obj):
        name = obj.file.name
        if name.startswith(OLD_LIBRARY_PREFIX):
            # Antes: biblioteca montada em media/library -> agora é a própria raiz
            obj.file.name = name[len(OLD_LIBRARY_PREFIX):]
            self.fixed += 1
            return True
        if abs_path(name).exists():
            return False
        # Upload antigo guardado fora da biblioteca -> vai para a pasta real correspondente
        folder_dir = abs_path(obj.folder.rel_path) if obj.folder else abs_path("")
        dest = self._move_from_legacy(name, folder_dir / Path(name).name)
        if dest:
            obj.file.name = rel(dest)
            return True
        self.missing += 1
        return False

    def migrate_cache(self, obj, field_name):
        field = getattr(obj, field_name)
        if not field or field.name.startswith(settings.APP_DIR + "/"):
            return False
        dest = self._move_from_legacy(field.name, abs_path(f"{settings.APP_DIR}/{field.name}"))
        field.name = rel(dest) if dest else ""
        return True

    def migrate_playback(self, video):
        """MP4 convertido guardado à parte: passa a substituir o original (original -> lixeira)."""
        if not video.playback_file:
            return False
        legacy_name = video.playback_file.name
        original = abs_path(video.file.name)
        dest = self._move_from_legacy(legacy_name, original.with_suffix(".mp4"))
        video.playback_file = ""
        if dest:
            move_to_trash(video.file.name)
            video.file.name = rel(dest)
            video.size = dest.stat().st_size
        return True

    def cleanup_legacy(self):
        """Remove da mídia antiga apenas diretórios vazios e temporários."""
        if not self.legacy.is_dir():
            return
        shutil.rmtree(self.legacy / ".tmp", ignore_errors=True)
        for path in sorted(self.legacy.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()
        leftovers = [p for p in self.legacy.rglob("*") if p.is_file()]
        if leftovers:
            self.stdout.write(self.style.WARNING(
                f"{len(leftovers)} arquivo(s) antigo(s) sem registro continuam em {self.legacy} "
                f"(ex.: {leftovers[0].relative_to(self.legacy)}). Verifique e apague se não precisar."
            ))
