from django.urls import path

from . import views

app_name = "streaming"

urlpatterns = [
    path("stream/<int:pk>/", views.stream_video, name="video"),
    path("media/<path:path>", views.protected_media, name="media"),
]
