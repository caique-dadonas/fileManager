"""Leitura de imagens (inclusive HEIC/AVIF/RAW), miniaturas, prévias e metadados EXIF."""
import io
import logging
import os
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from PIL import Image, ImageOps

from ..models import Photo

logger = logging.getLogger(__name__)

try:  # HEIC / HEIF / AVIF
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:  # pragma: no cover
    logger.warning("pillow-heif não instalado: HEIC/HEIF não serão suportados")

# Panoramas e fotos de alta resolução são legítimos aqui
Image.MAX_IMAGE_PIXELS = 400_000_000

THUMB_SIZE = (640, 640)
PREVIEW_SIZE = (2560, 2560)

EXIF_IFD = 0x8769
TAG_DATETIME_ORIGINAL = 36867
TAG_DATETIME = 306
TAG_MAKE = 271
TAG_MODEL = 272


class PhotoError(Exception):
    pass


def is_image(filename):
    return Path(filename).suffix.lower() in settings.IMAGE_EXTENSIONS


# ---------------------------------------------------------------- leitura
def _open_raw(path):
    import rawpy

    with rawpy.imread(path) as raw:
        # A maioria dos RAW traz um JPEG de prévia embutido: muito mais rápido
        try:
            thumb = raw.extract_thumb()
            if thumb.format == rawpy.ThumbFormat.JPEG:
                img = Image.open(io.BytesIO(thumb.data))
                img.load()
                if max(img.size) >= 1200:
                    return img
        except (rawpy.LibRawNoThumbnailError, rawpy.LibRawUnsupportedThumbnailError):
            pass
        rgb = raw.postprocess(use_camera_wb=True, half_size=True, output_bps=8)
    return Image.fromarray(rgb)


def open_image(path):
    ext = Path(path).suffix.lower()
    if ext in settings.IMAGE_RAW_EXTENSIONS:
        return _open_raw(path)
    img = Image.open(path)
    if img.format == "JPEG":
        img.draft("RGB", PREVIEW_SIZE)  # decodifica já reduzido: bem mais rápido
    return img


def _to_rgb(img, keep_alpha=False):
    if img.mode in ("I;16", "I;16B", "I;16L", "I"):
        img = img.point(lambda v: v * (1 / 256)).convert("L")
    elif img.mode == "F":
        img = img.convert("L")
    has_alpha = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
    if has_alpha:
        img = img.convert("RGBA")
        if keep_alpha:
            return img
        background = Image.new("RGB", img.size, (17, 19, 18))
        background.paste(img, mask=img.getchannel("A"))
        return background
    return img.convert("RGB") if img.mode != "RGB" else img


def _exif_info(img):
    taken_at, camera = None, ""
    try:
        exif = img.getexif()
    except Exception:
        return taken_at, camera
    if not exif:
        return taken_at, camera

    raw_date = exif.get_ifd(EXIF_IFD).get(TAG_DATETIME_ORIGINAL) or exif.get(TAG_DATETIME)
    if raw_date:
        try:
            parsed = datetime.strptime(str(raw_date).strip("\x00 ")[:19], "%Y:%m:%d %H:%M:%S")
            taken_at = timezone.make_aware(parsed)
        except (ValueError, TypeError):
            pass

    make = str(exif.get(TAG_MAKE, "") or "").strip("\x00 ")
    model = str(exif.get(TAG_MODEL, "") or "").strip("\x00 ")
    camera = model if make and model.lower().startswith(make.lower()) else f"{make} {model}".strip()
    return taken_at, camera[:200]


def _encode(img, fmt, **opts):
    buffer = io.BytesIO()
    img.save(buffer, fmt, **opts)
    return ContentFile(buffer.getvalue())


# ---------------------------------------------------------------- processamento
def process_photo(photo):
    path = photo.file.path
    if not os.path.exists(path):
        raise PhotoError("Arquivo não encontrado.")

    photo.size = os.path.getsize(path)
    if photo.extension == ".svg":
        photo.status = Photo.STATUS_READY
        photo.save(update_fields=["size", "status"])
        return

    try:
        img = open_image(path)
        if getattr(img, "is_animated", False):
            img.seek(0)
        taken_at, camera = _exif_info(img)
        img = ImageOps.exif_transpose(img)
        img.load()
    except Exception as exc:
        raise PhotoError(f"Não foi possível ler a imagem: {exc}") from exc

    # Em JPEG com draft() o tamanho já vem reduzido; pega o real do arquivo
    photo.width, photo.height = img.size
    if photo.extension in (".jpg", ".jpeg", ".jfif", ".pjpeg"):
        with Image.open(path) as original:
            w, h = original.size
            orientation = original.getexif().get(0x0112, 1)
            photo.width, photo.height = (h, w) if orientation in (5, 6, 7, 8) else (w, h)
    photo.taken_at = photo.taken_at or taken_at
    photo.camera = photo.camera or camera

    old_files = [f.name for f in (photo.thumbnail, photo.preview) if f]

    thumb = _to_rgb(img.copy(), keep_alpha=True)
    thumb.thumbnail(THUMB_SIZE, Image.LANCZOS)
    photo.thumbnail.save(f"photo_{photo.pk}.webp", _encode(thumb, "WEBP", quality=80, method=4), save=False)

    if photo.extension not in settings.IMAGE_BROWSER_EXTENSIONS:
        preview = _to_rgb(img.copy())
        preview.thumbnail(PREVIEW_SIZE, Image.LANCZOS)
        photo.preview.save(
            f"photo_{photo.pk}.jpg", _encode(preview, "JPEG", quality=88, optimize=True, progressive=True),
            save=False,
        )

    photo.status = Photo.STATUS_READY
    photo.error = ""
    # update_fields: se a foto foi excluída durante o processamento, não a recria
    photo.save(update_fields=["size", "width", "height", "taken_at", "camera",
                              "thumbnail", "preview", "status", "error"])

    storage = photo.thumbnail.storage
    for name in old_files:
        if name not in (photo.thumbnail.name, photo.preview.name):
            storage.delete(name)


def claim_next_photo():
    """Próxima foto da fila (um único worker de fotos processa em sequência)."""
    return Photo.objects.filter(status=Photo.STATUS_PENDING).order_by("created_at").first()


def run_photo_job(photo):
    try:
        process_photo(photo)
        return True
    except Exception as exc:
        logger.error("Falha ao processar foto #%s: %s", photo.pk, exc)
        Photo.objects.filter(pk=photo.pk).update(status=Photo.STATUS_FAILED, error=str(exc)[:2000])
        return False
