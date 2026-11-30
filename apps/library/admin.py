from django.contrib import admin

from .models import Folder, Photo, Video, WatchProgress


@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "source_path", "created_at")
    search_fields = ("name",)
    list_filter = ("parent",)


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ("title", "folder", "duration", "cover_mode", "is_featured", "created_at")
    list_filter = ("is_featured", "cover_mode", "folder")
    search_fields = ("title", "description")
    filter_horizontal = ("favorited_by",)


@admin.register(WatchProgress)
class WatchProgressAdmin(admin.ModelAdmin):
    list_display = ("user", "video", "position", "duration", "updated_at")


@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    list_display = ("title", "folder", "status", "width", "height", "taken_at", "created_at")
    list_filter = ("status", "folder")
    search_fields = ("title", "camera")
    filter_horizontal = ("favorited_by",)
