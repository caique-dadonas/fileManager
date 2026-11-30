from django.conf import settings
from django.db import models
from django.urls import reverse

from .storage import library_upload_to


class Folder(models.Model):
    name = models.CharField("nome", max_length=200)
    parent = models.ForeignKey(
        "self", verbose_name="pasta pai", null=True, blank=True,
        on_delete=models.CASCADE, related_name="children",
    )
    description = models.TextField("descrição", blank=True)
    cover = models.ImageField("capa", upload_to=".reelvault/covers/folders/", blank=True, max_length=500)
    # (legado) não é mais usado: o caminho real vem de rel_path
    source_path = models.CharField(max_length=1000, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "pasta"
        verbose_name_plural = "pastas"
        constraints = [
            models.UniqueConstraint(
                fields=["parent", "name"], name="unique_folder_name_per_parent",
                nulls_distinct=False,
            )
        ]

    def __str__(self):
        return self.path_display

    def get_absolute_url(self):
        return reverse("library:folder_detail", args=[self.pk])

    @property
    def ancestors(self):
        chain, node = [], self.parent
        while node is not None:
            chain.insert(0, node)
            node = node.parent
        return chain

    @property
    def rel_path(self):
        """Caminho real da pasta dentro da biblioteca (ex.: 'Séries/Temporada 1')."""
        return "/".join([f.name for f in self.ancestors] + [self.name])

    @property
    def path_display(self):
        return " / ".join([f.name for f in self.ancestors] + [self.name])

    def descendant_ids(self):
        ids, frontier = [self.pk], [self.pk]
        while frontier:
            frontier = list(Folder.objects.filter(parent_id__in=frontier).values_list("pk", flat=True))
            ids.extend(frontier)
        return ids

    def subtree_videos(self):
        return Video.objects.filter(folder_id__in=self.descendant_ids())

    def subtree_photos(self):
        return Photo.objects.filter(folder_id__in=self.descendant_ids())

    @property
    def display_cover(self):
        """URL da capa: imagem própria > capa de vídeo > miniatura de foto."""
        if self.cover:
            return self.cover.url
        ids = self.descendant_ids()
        video = Video.objects.filter(folder_id__in=ids).exclude(cover="").order_by("-created_at").first()
        if video:
            return video.cover.url
        photo = Photo.objects.filter(folder_id__in=ids).exclude(thumbnail="").order_by("-created_at").first()
        return photo.thumbnail.url if photo else None


class Video(models.Model):
    COVER_RANDOM = "random"
    COVER_SECOND = "second"
    COVER_UPLOAD = "upload"
    COVER_CHOICES = [
        (COVER_RANDOM, "Frame em segundo aleatório"),
        (COVER_SECOND, "Frame em segundo específico"),
        (COVER_UPLOAD, "Enviar imagem própria"),
    ]

    STATUS_READY = "ready"
    STATUS_PENDING = "pending"
    STATUS_CONVERTING = "converting"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_READY, "Pronto"),
        (STATUS_PENDING, "Na fila"),
        (STATUS_CONVERTING, "Convertendo"),
        (STATUS_FAILED, "Falha na conversão"),
    ]

    title = models.CharField("título", max_length=255)
    description = models.TextField("descrição", blank=True)
    folder = models.ForeignKey(
        Folder, verbose_name="pasta", null=True, blank=True,
        on_delete=models.CASCADE, related_name="videos",
    )
    file = models.FileField("arquivo", upload_to=library_upload_to, max_length=1000)
    # MP4 gerado pela conversão (usado no player quando existe)
    playback_file = models.FileField("arquivo convertido", blank=True, max_length=1000)
    status = models.CharField("status", max_length=12, choices=STATUS_CHOICES, default=STATUS_READY, db_index=True)
    conversion_progress = models.PositiveSmallIntegerField("progresso da conversão", default=0)
    conversion_error = models.TextField("erro da conversão", blank=True)
    cover = models.ImageField("capa", upload_to=".reelvault/covers/videos/", blank=True, max_length=500)
    cover_mode = models.CharField(max_length=10, choices=COVER_CHOICES, default=COVER_RANDOM)
    cover_second = models.FloatField("segundo da capa", null=True, blank=True)
    duration = models.FloatField("duração (s)", null=True, blank=True)
    size = models.BigIntegerField("tamanho (bytes)", default=0)
    # Dimensões de exibição (já considerando rotação de vídeos de celular)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    is_featured = models.BooleanField("destaque na página inicial", default=False)
    favorited_by = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="favorite_videos"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "vídeo"
        verbose_name_plural = "vídeos"

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("library:video_detail", args=[self.pk])

    @property
    def is_ready(self):
        return self.status == self.STATUS_READY

    @property
    def is_vertical(self):
        return bool(self.width and self.height and self.height > self.width)

    @property
    def stream_path(self):
        """Arquivo entregue ao player: o MP4 convertido, se houver, senão o original."""
        return self.playback_file.path if self.playback_file else self.file.path


class WatchProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="progress")
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name="progress")
    position = models.FloatField(default=0)
    duration = models.FloatField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [models.UniqueConstraint(fields=["user", "video"], name="unique_progress")]

    @property
    def percent(self):
        total = self.duration or self.video.duration or 0
        return round(min(self.position / total * 100, 100), 1) if total else 0


class Photo(models.Model):
    STATUS_PENDING = "pending"
    STATUS_READY = "ready"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Processando"),
        (STATUS_READY, "Pronta"),
        (STATUS_FAILED, "Falha ao processar"),
    ]

    title = models.CharField("título", max_length=255)
    folder = models.ForeignKey(
        Folder, verbose_name="pasta", null=True, blank=True,
        on_delete=models.CASCADE, related_name="photos",
    )
    file = models.FileField("arquivo", upload_to=library_upload_to, max_length=1000)
    # Miniatura para grades (WebP) e prévia JPEG para formatos que o navegador não abre (HEIC, RAW, TIFF...)
    thumbnail = models.ImageField("miniatura", upload_to=".reelvault/thumbs/", blank=True, max_length=500)
    preview = models.ImageField("prévia", upload_to=".reelvault/previews/", blank=True, max_length=500)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    size = models.BigIntegerField("tamanho (bytes)", default=0)
    taken_at = models.DateTimeField("data da foto", null=True, blank=True)
    camera = models.CharField("câmera", max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    error = models.TextField(blank=True)
    favorited_by = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="favorite_photos"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "foto"
        verbose_name_plural = "fotos"

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("library:photo_detail", args=[self.pk])

    @property
    def extension(self):
        from pathlib import Path
        return Path(self.file.name).suffix.lower()

    @property
    def format_label(self):
        return self.extension.lstrip(".").upper()

    @property
    def display_url(self):
        """Imagem grande exibida no visualizador."""
        if self.preview:
            return self.preview.url
        if self.extension in settings.IMAGE_BROWSER_EXTENSIONS:
            return self.file.url
        return self.thumbnail.url if self.thumbnail else ""

    @property
    def thumb_url(self):
        if self.thumbnail:
            return self.thumbnail.url
        if self.extension == ".svg":
            return self.file.url
        return ""
