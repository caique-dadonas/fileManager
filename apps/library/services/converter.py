"""Conversão de vídeos (MKV, AVI...) para MP4 compatível com navegadores.

- Vídeo H.264 8-bit + áudio AAC/MP3: apenas remux (troca de contêiner, rápido).
- Caso contrário: recodifica o que for incompatível (libx264 / AAC).
"""
import json
import logging
import os
import subprocess
import tempfile
import time
from pathlib import Path

from django.conf import settings
from django.db import transaction

from ..models import Video
from .media import probe_duration

logger = logging.getLogger(__name__)

BROWSER_VIDEO_CODECS = {"h264"}
BROWSER_PIX_FMTS = {"yuv420p", "yuvj420p"}
BROWSER_AUDIO_CODECS = {"aac", "mp3"}


class ConversionError(Exception):
    pass


# ---------------------------------------------------------------- Fila
def needs_conversion(video):
    return Path(video.file.name).suffix.lower() in settings.CONVERT_EXTENSIONS


def queue_if_needed(video):
    """Marca o vídeo para conversão se a extensão exigir. Retorna True se entrou na fila."""
    if needs_conversion(video) and not video.playback_file:
        Video.objects.filter(pk=video.pk).update(
            status=Video.STATUS_PENDING, conversion_progress=0, conversion_error=""
        )
        video.status = Video.STATUS_PENDING
        return True
    return False


def queue_pending_conversions():
    """Enfileira vídeos já cadastrados que precisam de conversão e ainda não foram convertidos."""
    count = 0
    candidates = Video.objects.filter(status=Video.STATUS_READY, playback_file="")
    for video in candidates.only("pk", "file", "playback_file", "status"):
        if queue_if_needed(video):
            count += 1
    return count


def claim_next():
    with transaction.atomic():
        video = (
            Video.objects.select_for_update(skip_locked=True)
            .filter(status=Video.STATUS_PENDING)
            .order_by("created_at")
            .first()
        )
        if video:
            video.status = Video.STATUS_CONVERTING
            video.conversion_progress = 0
            video.conversion_error = ""
            video.save(update_fields=["status", "conversion_progress", "conversion_error"])
        return video


# ---------------------------------------------------------------- ffmpeg
def probe_streams(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,pix_fmt",
         "-of", "json", path],
        capture_output=True, text=True, timeout=120,
    )
    if result.returncode != 0:
        raise ConversionError(f"ffprobe falhou: {result.stderr.strip()[:500]}")
    streams = json.loads(result.stdout or "{}").get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise ConversionError("Nenhuma faixa de vídeo encontrada.")
    return video, audio


def build_command(src, dst, video_stream, audio_stream):
    copy_video = (
        video_stream.get("codec_name") in BROWSER_VIDEO_CODECS
        and video_stream.get("pix_fmt") in BROWSER_PIX_FMTS
    )
    copy_audio = audio_stream is None or audio_stream.get("codec_name") in BROWSER_AUDIO_CODECS

    cmd = ["ffmpeg", "-y", "-v", "error", "-nostats", "-i", src,
           "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn"]
    if copy_video:
        cmd += ["-c:v", "copy"]
    else:
        cmd += ["-c:v", "libx264", "-preset", settings.CONVERT_PRESET,
                "-crf", str(settings.CONVERT_CRF), "-pix_fmt", "yuv420p"]
    if copy_audio:
        cmd += ["-c:a", "copy"]
    else:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ac", "2"]
    cmd += ["-movflags", "+faststart", "-f", "mp4", "-progress", "pipe:1", dst]
    return cmd, copy_video and copy_audio


def run_ffmpeg(cmd, duration, on_progress):
    with tempfile.TemporaryFile() as stderr:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=stderr, text=True)
        for line in proc.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" and duration and value.isdigit():
                on_progress(min(int(int(value) / 1_000_000 / duration * 100), 99))
        proc.wait()
        if proc.returncode != 0:
            stderr.seek(0)
            raise ConversionError(stderr.read().decode(errors="replace").strip()[-1500:] or "ffmpeg falhou")


# ---------------------------------------------------------------- Conversão
def convert_video(video):
    src = video.file.path
    out_dir = Path(settings.MEDIA_ROOT) / settings.CONVERTED_SUBDIR
    out_dir.mkdir(parents=True, exist_ok=True)
    final_name = f"{settings.CONVERTED_SUBDIR}/video_{video.pk}_{int(time.time())}.mp4"
    final_path = Path(settings.MEDIA_ROOT) / final_name
    tmp_path = final_path.with_suffix(".part")

    last = {"value": -1}

    def on_progress(pct):
        if pct != last["value"]:
            last["value"] = pct
            Video.objects.filter(pk=video.pk).update(conversion_progress=pct)

    try:
        if not os.path.exists(src):
            raise ConversionError("Arquivo original não encontrado.")
        video_stream, audio_stream = probe_streams(src)
        duration = video.duration or probe_duration(src)
        cmd, remux_only = build_command(src, str(tmp_path), video_stream, audio_stream)
        logger.info("Convertendo #%s (%s): %s", video.pk, "remux" if remux_only else "transcode", src)
        run_ffmpeg(cmd, duration, on_progress)
        os.replace(tmp_path, final_path)
    except Exception as exc:
        tmp_path.unlink(missing_ok=True)
        Video.objects.filter(pk=video.pk).update(
            status=Video.STATUS_FAILED, conversion_error=str(exc)[:2000]
        )
        logger.error("Falha ao converter #%s: %s", video.pk, exc)
        return False

    # O vídeo pode ter sido excluído durante a conversão
    video = Video.objects.filter(pk=video.pk).first()
    if video is None:
        final_path.unlink(missing_ok=True)
        return False

    if not video.is_library_file and settings.CONVERT_DELETE_ORIGINAL_UPLOAD:
        # Upload: o MP4 passa a ser o arquivo principal e o original é apagado
        old = video.file.name
        video.file.name = final_name
        video.playback_file = ""
        video.file.storage.delete(old)
    else:
        # Biblioteca (somente leitura) ou original mantido: MP4 fica ao lado
        if video.playback_file:
            video.playback_file.storage.delete(video.playback_file.name)
        video.playback_file.name = final_name

    video.status = Video.STATUS_READY
    video.conversion_progress = 100
    video.conversion_error = ""
    video.size = final_path.stat().st_size
    video.save()
    logger.info("Vídeo #%s convertido: %s", video.pk, final_name)
    return True
