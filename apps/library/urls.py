from django.urls import path

from . import views

app_name = "library"

urlpatterns = [
    path("", views.home, name="home"),
    path("buscar/", views.search, name="search"),
    path("favoritos/", views.favorites, name="favorites"),
    # Pastas
    path("pastas/", views.folder_detail, name="folders"),
    path("pastas/nova/", views.folder_create, name="folder_create"),
    path("pastas/escanear/", views.library_scan, name="library_scan"),
    path("pastas/<int:pk>/", views.folder_detail, name="folder_detail"),
    path("pastas/<int:pk>/editar/", views.folder_edit, name="folder_edit"),
    path("pastas/<int:pk>/excluir/", views.folder_delete, name="folder_delete"),
    # Vídeos
    path("videos/enviar/", views.video_upload, name="video_upload"),
    path("videos/<int:pk>/", views.video_detail, name="video_detail"),
    path("videos/<int:pk>/editar/", views.video_edit, name="video_edit"),
    path("videos/<int:pk>/excluir/", views.video_delete, name="video_delete"),
    path("videos/<int:pk>/capa/aleatoria/", views.video_cover_random, name="video_cover_random"),
    path("videos/<int:pk>/capa/frame/", views.video_cover_at, name="video_cover_at"),
    path("videos/<int:pk>/progresso/", views.video_progress, name="video_progress"),
    path("videos/<int:pk>/favorito/", views.video_favorite, name="video_favorite"),
    path("videos/<int:pk>/status/", views.video_status, name="video_status"),
    path("videos/<int:pk>/converter/", views.video_convert, name="video_convert"),
]
