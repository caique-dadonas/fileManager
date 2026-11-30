"""Importa a biblioteca montada em MEDIA_ROOT/library espelhando a estrutura de pastas."""
import os
from pathlib import Path

from django.conf import settings

from ..models import Folder, Video
from .converter import queue_if_needed
from .media import generate_cover, refresh_metadata


def _pretty_title(filename):
    return Path(filename).stem.replace("_", " ").replace(".", " ").strip()


class LibraryScanner:
    def __init__(self, generate_covers=True):
        self.media_root = Path(settings.MEDIA_ROOT)
        self.root = self.media_root / settings.LIBRARY_SUBDIR
        self.generate_covers = generate_covers
        self.folder_cache = {}
        self.stats = {"folders": 0, "videos": 0, "removed": 0, "queued": 0}

    def folder_for(self, rel_dir):
        """rel_dir: Path relativo à raiz da biblioteca. Path('.') = raiz (sem pasta)."""
        key = rel_dir.as_posix()
        if key in ("", "."):
            return None
        if key in self.folder_cache:
            return self.folder_cache[key]

        parent = self.folder_for(rel_dir.parent)
        folder = Folder.objects.filter(source_path=key).first()
        if folder is None:
            folder, created = Folder.objects.get_or_create(parent=parent, name=rel_dir.name)
            if created:
                self.stats["folders"] += 1
            folder.source_path = key
            folder.save(update_fields=["source_path"])
        self.folder_cache[key] = folder
        return folder

    def run(self):
        if not self.root.is_dir():
            return self.stats

        known = set(
            Video.objects.filter(file__startswith=f"{settings.LIBRARY_SUBDIR}/").values_list("file", flat=True)
        )

        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            for filename in sorted(filenames):
                if filename.startswith(".") or Path(filename).suffix.lower() not in settings.VIDEO_EXTENSIONS:
                    continue
                full = Path(dirpath) / filename
                rel_to_media = full.relative_to(self.media_root).as_posix()
                if rel_to_media in known:
                    continue

                folder = self.folder_for(Path(dirpath).relative_to(self.root))
                video = Video.objects.create(title=_pretty_title(filename), folder=folder, file=rel_to_media)
                refresh_metadata(video)
                if self.generate_covers:
                    generate_cover(video)
                if queue_if_needed(video):
                    self.stats["queued"] += 1
                self.stats["videos"] += 1

        # Remove registros cujo arquivo sumiu da biblioteca
        for video in Video.objects.filter(file__startswith=f"{settings.LIBRARY_SUBDIR}/"):
            if not (self.media_root / video.file.name).exists():
                video.delete()
                self.stats["removed"] += 1

        return self.stats


def scan_library(generate_covers=True):
    return LibraryScanner(generate_covers=generate_covers).run()
