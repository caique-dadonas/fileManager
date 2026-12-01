from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import FolderForm, VideoEditForm, VideoUploadForm
from .models import Folder, Photo, Video, WatchProgress
from .services import files as trash
from .services.converter import queue_if_needed
from .services.files import abs_path, move_file_to_folder, rename_folder_on_disk
from .services.media import generate_cover, probe_dimensions, refresh_metadata, set_uploaded_cover
from .services.scanner import scan_library


def _is_ajax(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def _continue_watching(user, limit=12):
    qs = (
        WatchProgress.objects.filter(user=user, position__gt=5)
        .select_related("video", "video__folder")
    )
    return [p for p in qs[: limit * 2] if p.percent < 95][:limit]


# ---------------------------------------------------------------- Início
@login_required
def home(request):
    featured = list(Video.objects.filter(is_featured=True, status=Video.STATUS_READY).exclude(cover="")[:5])
    if not featured:
        featured = list(Video.objects.exclude(cover="")[:5])

    folder_rows = []
    for folder in Folder.objects.filter(parent=None)[:6]:
        videos = folder.subtree_videos().select_related("folder")[:12]
        if videos:
            folder_rows.append((folder, videos))

    return render(request, "library/home.html", {
        "featured": featured,
        "continue_watching": _continue_watching(request.user),
        "recent": Video.objects.select_related("folder")[:12],
        "folder_rows": folder_rows,
        "favorites": request.user.favorite_videos.all()[:12],
        "recent_photos": Photo.objects.filter(status=Photo.STATUS_READY).select_related("folder")[:18],
        "nav": "home",
    })


# ---------------------------------------------------------------- Pastas
FILTERS = ("todos", "videos", "fotos")


@login_required
def folder_detail(request, pk=None):
    folder = get_object_or_404(Folder, pk=pk) if pk else None
    kind = request.GET.get("tipo", "todos")
    if kind not in FILTERS:
        kind = "todos"

    videos = Video.objects.filter(folder=folder).select_related("folder").order_by("title")
    photos = Photo.objects.filter(folder=folder).order_by("taken_at", "title", "pk")
    counts = {"videos": videos.count(), "fotos": photos.count()}
    counts["todos"] = counts["videos"] + counts["fotos"]

    return render(request, "library/folder_detail.html", {
        "folder": folder,
        "subfolders": Folder.objects.filter(parent=folder),
        "videos": videos if kind in ("todos", "videos") else Video.objects.none(),
        "photos": photos if kind in ("todos", "fotos") else Photo.objects.none(),
        "kind": kind,
        "counts": counts,
        "nav": "folders",
    })


@login_required
def folder_create(request):
    initial = {"parent": request.GET.get("parent")}
    form = FolderForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        folder = form.save()
        abs_path(folder.rel_path).mkdir(parents=True, exist_ok=True)
        messages.success(request, f"Pasta “{folder.name}” criada.")
        return redirect(folder)
    return render(request, "library/folder_form.html", {"form": form, "nav": "folders"})


@login_required
def folder_edit(request, pk):
    folder = get_object_or_404(Folder, pk=pk)
    old_rel = folder.rel_path
    form = FolderForm(request.POST or None, request.FILES or None, instance=folder)
    if request.method == "POST" and form.is_valid():
        try:
            # Renomear/mover a pasta aqui renomeia/move a pasta real no disco
            rename_folder_on_disk(old_rel, form.instance.rel_path)
        except (FileExistsError, OSError) as exc:
            form.add_error("name", str(exc))
        else:
            form.save()
            messages.success(request, "Pasta atualizada.")
            return redirect(folder)
    return render(request, "library/folder_form.html", {"form": form, "folder": folder, "nav": "folders"})


@login_required
def folder_delete(request, pk):
    folder = get_object_or_404(Folder, pk=pk)
    if request.method == "POST":
        parent = folder.parent
        folder.delete()
        messages.success(request, "Pasta movida para a lixeira.")
        return redirect(parent or "library:folders")
    return render(request, "library/confirm_delete.html", {
        "object": folder,
        "warning": "A pasta inteira (subpastas, vídeos e fotos) será movida para a Lixeira, "
                   "de onde pode ser restaurada.",
        "cancel_url": folder.get_absolute_url(),
    })


# ---------------------------------------------------------------- Vídeos
@login_required
def video_detail(request, pk):
    video = get_object_or_404(Video.objects.select_related("folder"), pk=pk)
    if video.width is None and video.is_ready:
        video.width, video.height = probe_dimensions(video.stream_path)
        if video.width:
            Video.objects.filter(pk=video.pk).update(width=video.width, height=video.height)
    progress = WatchProgress.objects.filter(user=request.user, video=video).first()
    related = Video.objects.filter(folder=video.folder).exclude(pk=video.pk)[:12]
    return render(request, "library/video_detail.html", {
        "video": video,
        "resume": progress.position if progress and progress.percent < 95 else 0,
        "related": related,
        "is_favorite": video.favorited_by.filter(pk=request.user.pk).exists(),
    })


@login_required
def video_upload(request):
    form = VideoUploadForm(request.POST or None, request.FILES or None,
                           initial={"folder": request.GET.get("folder")})
    if request.method == "POST":
        if form.is_valid():
            video = form.save(commit=False)
            video.title = form.cleaned_data["title"]
            video.save()
            refresh_metadata(video)

            mode = form.cleaned_data["cover_mode"]
            if mode == Video.COVER_UPLOAD:
                set_uploaded_cover(video, form.cleaned_data["cover_image"])
            elif mode == Video.COVER_SECOND:
                generate_cover(video, second=form.cleaned_data["cover_second"])
            else:
                generate_cover(video)

            queued = queue_if_needed(video)
            if not request.POST.get("batch"):  # em lote o JS mostra o resumo
                if queued:
                    messages.success(request, f"“{video.title}” enviado e na fila de conversão para MP4.")
                else:
                    messages.success(request, f"“{video.title}” enviado.")
            if _is_ajax(request):
                return JsonResponse({"ok": True, "redirect": video.get_absolute_url()})
            return redirect(video)
        if _is_ajax(request):
            return JsonResponse({"ok": False, "errors": form.errors}, status=400)
    return render(request, "library/video_upload.html", {"form": form, "nav": "upload"})


@login_required
def video_edit(request, pk):
    video = get_object_or_404(Video, pk=pk)
    old_folder_id = video.folder_id
    form = VideoEditForm(request.POST or None, request.FILES or None, instance=video)
    if request.method == "POST" and form.is_valid():
        video = form.save(commit=False)
        if video.folder_id != old_folder_id:
            move_file_to_folder(video.file, video.folder)  # move o arquivo real
        video.save()
        form.save_m2m()
        if form.cleaned_data.get("cover_image"):
            set_uploaded_cover(video, form.cleaned_data["cover_image"])
        messages.success(request, "Vídeo atualizado.")
        return redirect(video)
    return render(request, "library/video_edit.html", {"form": form, "video": video})


@login_required
def video_delete(request, pk):
    video = get_object_or_404(Video, pk=pk)
    if request.method == "POST":
        folder = video.folder
        video.delete()
        messages.success(request, "Vídeo movido para a lixeira.")
        return redirect(folder or "library:folders")
    return render(request, "library/confirm_delete.html", {
        "object": video,
        "warning": "O arquivo será movido para a Lixeira, de onde pode ser restaurado.",
        "cancel_url": video.get_absolute_url(),
    })


@login_required
@require_POST
def video_cover_random(request, pk):
    video = get_object_or_404(Video, pk=pk)
    ok = generate_cover(video)
    return _cover_response(request, video, ok)


@login_required
@require_POST
def video_cover_at(request, pk):
    video = get_object_or_404(Video, pk=pk)
    try:
        second = float(request.POST.get("second", ""))
    except ValueError:
        second = None
    ok = second is not None and generate_cover(video, second=second)
    return _cover_response(request, video, ok)


def _cover_response(request, video, ok):
    if _is_ajax(request):
        return JsonResponse({
            "ok": bool(ok),
            "cover_url": video.cover.url if video.cover else "",
            "second": video.cover_second,
        }, status=200 if ok else 400)
    if ok:
        messages.success(request, "Capa atualizada.")
    else:
        messages.error(request, "Não foi possível gerar a capa.")
    return redirect(request.POST.get("next") or video.get_absolute_url())


@login_required
@require_POST
def video_progress(request, pk):
    video = get_object_or_404(Video, pk=pk)
    try:
        position = max(float(request.POST.get("position", 0)), 0)
        duration = max(float(request.POST.get("duration", 0)), 0)
    except ValueError:
        return JsonResponse({"ok": False}, status=400)
    WatchProgress.objects.update_or_create(
        user=request.user, video=video, defaults={"position": position, "duration": duration}
    )
    return JsonResponse({"ok": True})


@login_required
def video_status(request, pk):
    video = get_object_or_404(Video, pk=pk)
    return JsonResponse({
        "status": video.status,
        "label": video.get_status_display(),
        "progress": video.conversion_progress,
        "error": video.conversion_error,
    })


@login_required
@require_POST
def video_convert(request, pk):
    """Recoloca na fila um vídeo cuja conversão falhou."""
    video = get_object_or_404(Video, pk=pk)
    if video.status in (Video.STATUS_FAILED, Video.STATUS_READY) and not queue_if_needed(video):
        messages.error(request, "Este vídeo não precisa de conversão.")
    else:
        messages.success(request, "Vídeo colocado na fila de conversão.")
    return redirect(video)


@login_required
@require_POST
def video_favorite(request, pk):
    video = get_object_or_404(Video, pk=pk)
    if video.favorited_by.filter(pk=request.user.pk).exists():
        video.favorited_by.remove(request.user)
        favorite = False
    else:
        video.favorited_by.add(request.user)
        favorite = True
    if _is_ajax(request):
        return JsonResponse({"ok": True, "favorite": favorite})
    return redirect(video)


# ---------------------------------------------------------------- Listas
@login_required
def favorites(request):
    return render(request, "library/video_list.html", {
        "title": "Favoritos",
        "videos": request.user.favorite_videos.select_related("folder"),
        "photos": request.user.favorite_photos.select_related("folder"),
        "empty": "Você ainda não favoritou nada.",
        "nav": "favorites",
    })


@login_required
def search(request):
    q = request.GET.get("q", "").strip()
    videos = Video.objects.none()
    folders = Folder.objects.none()
    photos = Photo.objects.none()
    if q:
        videos = Video.objects.filter(Q(title__icontains=q) | Q(description__icontains=q)).select_related("folder")
        folders = Folder.objects.filter(name__icontains=q)
        photos = Photo.objects.filter(Q(title__icontains=q) | Q(camera__icontains=q))[:200]
    return render(request, "library/video_list.html", {
        "title": f"Resultados para “{q}”" if q else "Buscar",
        "videos": videos,
        "folders": folders,
        "photos": photos,
        "q": q,
        "empty": "Nada encontrado.",
    })


@staff_member_required
@require_POST
def library_scan(request):
    stats = scan_library()
    messages.success(
        request,
        f"Biblioteca escaneada: {stats['videos']} vídeo(s), {stats['photos']} foto(s) e "
        f"{stats['folders']} pasta(s) novos, "
        f"{stats['queued']} na fila de conversão, {stats['removed']} removido(s).",
    )
    return redirect("library:folders")


# ---------------------------------------------------------------- Lixeira
@login_required
def trash_list(request):
    items = trash.list_trash()
    return render(request, "library/trash.html", {
        "items": items,
        "total_size": sum(i["size"] for i in items),
        "nav": "trash",
    })


@login_required
@require_POST
def trash_restore(request, batch_id):
    try:
        restored = trash.restore_from_trash(batch_id)
    except FileNotFoundError:
        messages.error(request, "Item não encontrado na lixeira.")
        return redirect("library:trash")
    scan_library()
    messages.success(request, f"Restaurado em “{restored}”.")
    return redirect("library:trash")


@login_required
@require_POST
def trash_purge(request, batch_id):
    try:
        trash.purge_from_trash(batch_id)
        messages.success(request, "Item excluído definitivamente.")
    except FileNotFoundError:
        messages.error(request, "Item não encontrado na lixeira.")
    return redirect("library:trash")


@login_required
@require_POST
def trash_empty(request):
    count = trash.empty_trash()
    messages.success(request, f"Lixeira esvaziada ({count} item(ns) excluído(s) definitivamente).")
    return redirect("library:trash")
