from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from .forms import PhotoEditForm, PhotoUploadForm
from .models import Photo
from .services.files import move_file_to_folder
from .services.photos import is_image

PHOTO_ORDER = ("taken_at", "title", "pk")


def _is_ajax(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def _folder_url(folder):
    base = folder.get_absolute_url() if folder else reverse("library:folders")
    return base + "?tipo=fotos"


def _neighbors(photo):
    """Fotos anterior/seguinte na mesma pasta, na mesma ordem da grade."""
    ids = list(Photo.objects.filter(folder=photo.folder).order_by(*PHOTO_ORDER).values_list("pk", flat=True))
    index = ids.index(photo.pk)
    prev_id = ids[index - 1] if index > 0 else None
    next_id = ids[index + 1] if index < len(ids) - 1 else None
    return prev_id, next_id, index + 1, len(ids)


@login_required
def photo_detail(request, pk):
    photo = get_object_or_404(Photo.objects.select_related("folder"), pk=pk)
    prev_id, next_id, position, total = _neighbors(photo)
    neighbors = {p.pk: p for p in Photo.objects.filter(pk__in=[i for i in (prev_id, next_id) if i])}
    return render(request, "library/photo_detail.html", {
        "photo": photo,
        "prev_photo": neighbors.get(prev_id),
        "next_photo": neighbors.get(next_id),
        "position": position,
        "total": total,
        "is_favorite": photo.favorited_by.filter(pk=request.user.pk).exists(),
        "back_url": _folder_url(photo.folder),
    })


@login_required
def photo_upload(request):
    """Aceita várias imagens de uma vez (o JS envia uma por requisição para mostrar progresso)."""
    form = PhotoUploadForm(request.POST or None, initial={"folder": request.GET.get("folder")})
    if request.method == "POST":
        files = request.FILES.getlist("files")
        if form.is_valid() and files:
            folder = form.cleaned_data["folder"]
            created, rejected = [], []
            for upload in files:
                if not is_image(upload.name):
                    rejected.append(upload.name)
                    continue
                photo = Photo(title=Path(upload.name).stem, folder=folder)
                photo.file.save(upload.name, upload, save=False)
                photo.size = upload.size
                photo.save()
                created.append(photo.pk)

            if _is_ajax(request):
                status = 200 if created else 400
                return JsonResponse({"ok": bool(created), "created": created, "rejected": rejected}, status=status)
            if created:
                messages.success(request, f"{len(created)} foto(s) enviada(s). As miniaturas aparecem em instantes.")
            if rejected:
                messages.error(request, f"Formato não suportado: {', '.join(rejected[:5])}")
            return redirect(_folder_url(folder))
        if _is_ajax(request):
            return JsonResponse({"ok": False, "rejected": [], "error": "Selecione ao menos uma imagem."}, status=400)

    accept = ",".join(sorted(settings.IMAGE_EXTENSIONS)) + ",image/*"
    return render(request, "library/photo_upload.html", {"form": form, "accept": accept, "nav": "upload"})


@login_required
def photo_edit(request, pk):
    photo = get_object_or_404(Photo, pk=pk)
    old_folder_id = photo.folder_id
    form = PhotoEditForm(request.POST or None, instance=photo)
    if request.method == "POST" and form.is_valid():
        photo = form.save(commit=False)
        if photo.folder_id != old_folder_id:
            move_file_to_folder(photo.file, photo.folder)  # move o arquivo real
        photo.save()
        messages.success(request, "Foto atualizada.")
        return redirect(photo)
    return render(request, "library/photo_edit.html", {"form": form, "photo": photo})


@login_required
def photo_delete(request, pk):
    photo = get_object_or_404(Photo, pk=pk)
    if request.method == "POST":
        _, next_id, _, _ = _neighbors(photo)
        folder = photo.folder
        photo.delete()
        messages.success(request, "Foto movida para a lixeira.")
        if next_id:
            return redirect("library:photo_detail", pk=next_id)
        return redirect(_folder_url(folder))
    return render(request, "library/confirm_delete.html", {
        "object": photo,
        "warning": "O arquivo será movido para a Lixeira, de onde pode ser restaurado.",
        "cancel_url": photo.get_absolute_url(),
    })


@login_required
@require_POST
def photo_favorite(request, pk):
    photo = get_object_or_404(Photo, pk=pk)
    if photo.favorited_by.filter(pk=request.user.pk).exists():
        photo.favorited_by.remove(request.user)
        favorite = False
    else:
        photo.favorited_by.add(request.user)
        favorite = True
    if _is_ajax(request):
        return JsonResponse({"ok": True, "favorite": favorite})
    return redirect(photo)


@login_required
@require_POST
def photo_reprocess(request, pk):
    photo = get_object_or_404(Photo, pk=pk)
    Photo.objects.filter(pk=photo.pk).update(status=Photo.STATUS_PENDING, error="")
    messages.success(request, "Foto colocada na fila de processamento.")
    return redirect(photo)


@login_required
@require_GET
def photo_status(request):
    """Status em lote: ?ids=1,2,3 -> miniaturas prontas (usado pela grade enquanto processa)."""
    try:
        ids = [int(i) for i in request.GET.get("ids", "").split(",") if i][:500]
    except ValueError:
        return JsonResponse({"photos": []}, status=400)
    data = [
        {"id": p.pk, "status": p.status, "thumb": p.thumb_url}
        for p in Photo.objects.filter(pk__in=ids)
    ]
    return JsonResponse({"photos": data})


@login_required
@require_GET
def photo_download(request, pk):
    photo = get_object_or_404(Photo, pk=pk)
    path = Path(photo.file.path)
    if not path.exists():
        raise Http404
    return FileResponse(open(path, "rb"), as_attachment=True, filename=path.name)
