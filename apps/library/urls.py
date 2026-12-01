from django.urls import path

from . import photo_views, views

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
    # Lixeira
    path("lixeira/", views.trash_list, name="trash"),
    path("lixeira/esvaziar/", views.trash_empty, name="trash_empty"),
    path("lixeira/<str:batch_id>/restaurar/", views.trash_restore, name="trash_restore"),
    path("lixeira/<str:batch_id>/excluir/", views.trash_purge, name="trash_purge"),
    # Fotos
    path("enviar/", photo_views.photo_upload, name="upload"),
    path("fotos/enviar/", photo_views.photo_upload, name="photo_upload"),
    path("fotos/status/", photo_views.photo_status, name="photo_status"),
    path("fotos/<int:pk>/", photo_views.photo_detail, name="photo_detail"),
    path("fotos/<int:pk>/editar/", photo_views.photo_edit, name="photo_edit"),
    path("fotos/<int:pk>/excluir/", photo_views.photo_delete, name="photo_delete"),
    path("fotos/<int:pk>/favorito/", photo_views.photo_favorite, name="photo_favorite"),
    path("fotos/<int:pk>/reprocessar/", photo_views.photo_reprocess, name="photo_reprocess"),
    path("fotos/<int:pk>/baixar/", photo_views.photo_download, name="photo_download"),
]
