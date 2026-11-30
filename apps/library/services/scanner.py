"""Sincroniza o banco com a biblioteca (pasta Privado), espelhando a estrutura de pastas."""
import os
from pathlib import Path

from django.conf import settings

from ..models import Folder, Photo, Video
from .converter import queue_if_needed
from .media import generate_cover, refresh_metadata

# Pastas ignoradas: ocultas (.reelvault, .lixeira...), Synology (@eaDir), lixeiras SMB (#recycle)
IGNORED_PREFIXES = (".", "@", "#", "$")


def _pretty_title(filename):
    return Path(filename).stem.replace("_", " ").replace(".", " ").strip()


def _ignored(name):
    return name.startswith(IGNORED_PREFIXES)


class LibraryScanner:
    def __init__(self, generate_covers=True):
        self.root = Path(settings.MEDIA_ROOT)
        self.generate_covers = generate_covers
        self.folder_cache = {}
        self.stats = {"folders": 0, "videos": 0, "photos": 0, "removed": 0, "queued": 0}

    def folder_for(self, rel_dir):
        """rel_dir: Path relativo à raiz. Path('.') = raiz (sem pasta)."""
        key = rel_dir.as_posix()
        if key in ("", "."):
            return None
        if key not in self.folder_cache:
            parent = self.folder_for(rel_dir.parent)
            folder, created = Folder.objects.get_or_create(parent=parent, name=rel_dir.name)
            if created:
                self.stats["folders"] += 1
            self.folder_cache[key] = folder
        return self.folder_cache[key]

    def run(self):
        if not self.root.is_dir():
            return self.stats

        known = set(Video.objects.values_list("file", flat=True)) | set(Photo.objects.values_list("file", flat=True))
        new_photos = []

        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(d for d in dirnames if not _ignored(d))
            rel_dir = Path(dirpath).relative_to(self.root)
            folder = self.folder_for(rel_dir)  # cria também pastas vazias

            for filename in sorted(filenames):
                if _ignored(filename):
                    continue
                ext = Path(filename).suffix.lower()
                is_video = ext in settings.VIDEO_EXTENSIONS
                is_photo = ext in settings.IMAGE_EXTENSIONS
                if not (is_video or is_photo):
                    continue
                rel_file = (rel_dir / filename).as_posix()
                if rel_file in known:
                    continue

                if is_photo:
                    # Miniaturas são geradas pelo worker de fotos (scan fica rápido)
                    new_photos.append(Photo(title=Path(filename).stem, folder=folder, file=rel_file))
                    continue

                video = Video.objects.create(title=_pretty_title(filename), folder=folder, file=rel_file)
                refresh_metadata(video)
                if self.generate_covers:
                    generate_cover(video)
                if queue_if_needed(video):
                    self.stats["queued"] += 1
                self.stats["videos"] += 1

        Photo.objects.bulk_create(new_photos, batch_size=500)
        self.stats["photos"] = len(new_photos)

        # Proteção: biblioteca vazia/desmontada não deve apagar o catálogo inteiro
        if not any(not _ignored(entry.name) for entry in os.scandir(self.root)):
            self.stats["skipped_cleanup"] = True
            return self.stats

        # Remove do banco o que não existe mais no disco (apagado/movido pelo Finder, por ex.)
        for model in (Video, Photo):
            for item in model.objects.all():
                if not (self.root / item.file.name).exists():
                    item.delete()
                    self.stats["removed"] += 1
        for folder in Folder.objects.order_by("-pk"):
            if Folder.objects.filter(pk=folder.pk).exists() and not (self.root / folder.rel_path).is_dir():
                folder.delete()
                self.stats["removed"] += 1

        return self.stats


def scan_library(generate_covers=True):
    return LibraryScanner(generate_covers=generate_covers).run()
