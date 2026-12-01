"""Importação de arquivos enviados: fotos, vídeos e ZIPs (extraídos direto na biblioteca).

Nada fica duplicado: o ZIP é extraído na pasta escolhida e o próprio ZIP (arquivo temporário
do upload) é descartado ao fim da requisição.
"""
import logging
import os
import shutil
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from django.conf import settings

from ..models import Folder, Photo, Video
from ..storage import clean_filename
from .converter import queue_if_needed
from .files import abs_path, available_path, rel
from .media import generate_cover, refresh_metadata

logger = logging.getLogger(__name__)

PHOTOS_DIR = "Fotos"
VIDEOS_DIR = "Vídeos"
IGNORED_PREFIXES = (".", "@", "#", "$", "__MACOSX")


class ImportErrorMessage(Exception):
    """Erro com mensagem amigável para o usuário."""


def kind_of(name):
    ext = Path(name).suffix.lower()
    if ext in settings.VIDEO_EXTENSIONS:
        return "video"
    if ext in settings.IMAGE_EXTENSIONS:
        return "photo"
    if ext == ".zip":
        return "zip"
    return None


def _pretty_title(filename):
    return Path(filename).stem.replace("_", " ").strip() or Path(filename).stem


def ensure_folder(parent, name):
    """Pasta no banco + diretório real no disco."""
    folder, _ = Folder.objects.get_or_create(parent=parent, name=name)
    abs_path(folder.rel_path).mkdir(parents=True, exist_ok=True)
    return folder


def target_folder(base, kind, separate):
    if not separate:
        return base
    return ensure_folder(base, PHOTOS_DIR if kind == "photo" else VIDEOS_DIR)


def register_video(video):
    """Metadados, capa (frame aleatório) e fila de conversão para um vídeo já salvo."""
    refresh_metadata(video)
    generate_cover(video)
    return queue_if_needed(video)


def import_upload(upload, folder, separate=False):
    """Salva um arquivo enviado. Retorna um resumo {"photos": n, "videos": n, ...}."""
    kind = kind_of(upload.name)
    if kind is None:
        raise ImportErrorMessage("Formato não suportado.")
    if kind == "zip":
        return import_zip(upload, folder, separate)

    dest = target_folder(folder, kind, separate)
    summary = {"photos": 0, "videos": 0, "queued": 0, "skipped": 0, "folder": dest.pk if dest else None}
    if kind == "photo":
        photo = Photo(title=Path(upload.name).stem, folder=dest, size=upload.size)
        photo.file.save(upload.name, upload, save=False)
        photo.save()
        summary["photos"] = 1
    else:
        video = Video(title=_pretty_title(upload.name), folder=dest)
        video.file.save(upload.name, upload, save=False)
        video.save()
        summary["videos"] = 1
        summary["queued"] = int(register_video(video))
    return summary


def _safe_parts(member_name):
    """Caminho do item dentro do ZIP -> partes seguras (sem '..', sem caminho absoluto)."""
    parts = []
    for part in PurePosixPath(member_name.replace("\\", "/")).parts:
        if part in ("", ".", "..", "/"):
            continue
        if part.startswith(IGNORED_PREFIXES):
            return None  # __MACOSX/, .DS_Store, @eaDir...
        parts.append(clean_filename(part))
    return parts or None


def import_zip(upload, folder, separate=False):
    """Extrai o ZIP na pasta escolhida mantendo as subpastas internas.

    Fotos e vídeos são cadastrados; outros arquivos são ignorados.
    Com separate=True: <pasta>/Fotos/... e <pasta>/Vídeos/...
    """
    summary = {"photos": 0, "videos": 0, "queued": 0, "skipped": 0, "folder": folder.pk if folder else None}
    try:
        archive = zipfile.ZipFile(upload)
    except zipfile.BadZipFile:
        raise ImportErrorMessage("Arquivo ZIP inválido ou corrompido.")

    with archive:
        entries = []
        for info in archive.infolist():
            if info.is_dir():
                continue
            parts = _safe_parts(info.filename)
            kind = kind_of(parts[-1]) if parts else None
            if kind in ("photo", "video"):
                entries.append((info, parts, kind))
            else:
                summary["skipped"] += 1
        if not entries:
            raise ImportErrorMessage("O ZIP não tem fotos nem vídeos suportados.")
        if any(info.flag_bits & 0x1 for info, _, _ in entries):
            raise ImportErrorMessage("ZIP protegido por senha não é suportado.")

        # Espaço livre: o conteúdo descompactado precisa caber no disco
        needed = sum(info.file_size for info, _, _ in entries)
        free = shutil.disk_usage(settings.MEDIA_ROOT).free
        if needed > free:
            raise ImportErrorMessage(
                f"Sem espaço no disco: o ZIP precisa de {needed / 1024 ** 3:.1f} GB e há {free / 1024 ** 3:.1f} GB livres."
            )

        tmp_dir = Path(settings.FILE_UPLOAD_TEMP_DIR)
        folders = {}
        new_photos = []
        for info, parts, kind in entries:
            base = target_folder(folder, kind, separate)
            dest = base
            for name in parts[:-1]:
                key = (dest.pk if dest else None, name)
                if key not in folders:
                    folders[key] = ensure_folder(dest, name)
                dest = folders[key]

            # Extrai para um temporário e só então move (o scan nunca vê arquivo pela metade)
            tmp = tmp_dir / f"unzip_{uuid.uuid4().hex}.part"
            try:
                with archive.open(info) as src, open(tmp, "wb") as out:
                    shutil.copyfileobj(src, out, 1024 * 1024)
                os.chmod(tmp, settings.FILE_UPLOAD_PERMISSIONS)
                final = available_path(abs_path(dest.rel_path if dest else "") / parts[-1])
                os.replace(tmp, final)
            except Exception:
                tmp.unlink(missing_ok=True)
                logger.exception("Falha ao extrair %s", info.filename)
                summary["skipped"] += 1
                continue

            rel_file = rel(final)
            if kind == "photo":
                new_photos.append(Photo(title=final.stem, folder=dest, file=rel_file, size=info.file_size))
                summary["photos"] += 1
            else:
                video = Video.objects.create(title=_pretty_title(final.name), folder=dest, file=rel_file)
                summary["videos"] += 1
                summary["queued"] += int(register_video(video))

        Photo.objects.bulk_create(new_photos, batch_size=500)
    return summary
