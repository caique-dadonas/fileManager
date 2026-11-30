from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET

from apps.library.models import Video

from .ranged import ranged_file_response


@login_required
@require_GET
def stream_video(request, pk):
    video = get_object_or_404(Video, pk=pk)
    if not video.file or not Path(video.stream_path).exists():
        raise Http404("Arquivo de vídeo não encontrado")
    return ranged_file_response(request, video.stream_path)


@login_required
@require_GET
def protected_media(request, path):
    """Serve capas e outros arquivos de mídia somente para usuários logados."""
    root = Path(settings.MEDIA_ROOT).resolve()
    target = (root / path).resolve()
    if root not in target.parents or not target.is_file():
        raise Http404
    if Path(path).parts[0] == settings.TRASH_DIR:  # lixeira não é servida
        raise Http404
    response = ranged_file_response(request, str(target))
    response["Cache-Control"] = "private, max-age=86400"
    return response
