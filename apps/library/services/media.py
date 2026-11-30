"""Metadados e geração de capas usando ffprobe/ffmpeg."""
import json
import logging
import os
import random
import subprocess
import time

from django.core.files.base import ContentFile

logger = logging.getLogger(__name__)


def probe_duration(path):
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, timeout=60,
        )
        return float(result.stdout.strip())
    except (ValueError, subprocess.SubprocessError, OSError):
        logger.warning("Não foi possível ler a duração de %s", path)
        return None


def probe_dimensions(path):
    """(largura, altura) de exibição, trocando os lados quando o vídeo tem rotação de 90°/270°."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height:stream_tags=rotate:stream_side_data=rotation",
             "-of", "json", path],
            capture_output=True, text=True, timeout=60,
        )
        stream = json.loads(result.stdout or "{}").get("streams", [{}])[0]
    except (ValueError, IndexError, subprocess.SubprocessError, OSError):
        return None, None
    width, height = stream.get("width"), stream.get("height")
    if not width or not height:
        return None, None
    rotation = stream.get("tags", {}).get("rotate")
    for side in stream.get("side_data_list", []):
        rotation = side.get("rotation", rotation)
    try:
        if abs(int(float(rotation or 0))) % 180 == 90:
            width, height = height, width
    except ValueError:
        pass
    return width, height


def extract_frame(path, second):
    """Retorna os bytes JPEG do frame no segundo informado (ou None)."""
    try:
        result = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{second:.3f}", "-i", path,
             "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2",
             "-f", "image2", "-c:v", "mjpeg", "-q:v", "3", "pipe:1"],
            capture_output=True, timeout=120,
        )
    except (subprocess.SubprocessError, OSError):
        logger.exception("Falha ao executar ffmpeg em %s", path)
        return None
    return result.stdout or None


def random_second(duration):
    if not duration:
        return 1.0
    # evita aberturas e créditos: sorteia entre 10% e 85% do vídeo
    return random.uniform(duration * 0.10, duration * 0.85)


def refresh_metadata(video, save=True):
    path = video.file.path
    video.size = os.path.getsize(path) if os.path.exists(path) else 0
    video.duration = probe_duration(path)
    video.width, video.height = probe_dimensions(path)
    if save:
        video.save(update_fields=["size", "duration", "width", "height", "updated_at"])


def generate_cover(video, second=None):
    """Gera a capa a partir de um frame. Sem `second`, usa um segundo aleatório."""
    if video.duration is None:
        refresh_metadata(video, save=False)

    if second is None:
        second = random_second(video.duration)
        mode = video.COVER_RANDOM
    else:
        mode = video.COVER_SECOND
    if video.duration:
        second = max(0.0, min(float(second), max(video.duration - 0.5, 0)))

    data = extract_frame(video.file.path, second)
    if not data and second > 0:
        second = 0.0
        data = extract_frame(video.file.path, second)
    if not data:
        return False

    old_cover = video.cover.name if video.cover else None
    video.cover.save(f"video_{video.pk}_{int(time.time())}.jpg", ContentFile(data), save=False)
    video.cover_mode = mode
    video.cover_second = round(second, 2)
    video.save()

    if old_cover and old_cover != video.cover.name:
        video.cover.storage.delete(old_cover)
    return True


def set_uploaded_cover(video, image):
    old_cover = video.cover.name if video.cover else None
    video.cover = image
    video.cover_mode = video.COVER_UPLOAD
    video.cover_second = None
    video.save()
    if old_cover and old_cover != video.cover.name:
        video.cover.storage.delete(old_cover)
