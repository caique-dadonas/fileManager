from .models import Video


def sidebar(request):
    if not request.user.is_authenticated:
        return {}
    return {"sidebar_recent": Video.objects.exclude(cover="").select_related("folder")[:3]}
