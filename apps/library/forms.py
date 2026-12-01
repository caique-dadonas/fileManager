from pathlib import Path

from django import forms
from django.conf import settings

from .models import Folder, Photo, Video


class FolderChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.path_display


class StyledFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect)):
                continue
            widget.attrs.setdefault("class", "input")


class MultiSelectFileInput(forms.ClearableFileInput):
    """Permite escolher vários arquivos; o JS envia um por requisição (o servidor lê só um)."""
    allow_multiple_selected = True

    def value_from_datadict(self, data, files, name):
        return files.get(name)


class FolderForm(StyledFormMixin, forms.ModelForm):
    parent = FolderChoiceField(
        queryset=Folder.objects.all(), required=False, label="Dentro de", empty_label="— Raiz —"
    )

    class Meta:
        model = Folder
        fields = ["name", "parent", "description", "cover"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name or name in (".", "..") or name.startswith((".", "@", "#", "$")) or any(c in name for c in '/\\:*?"<>|'):
            raise forms.ValidationError("Nome inválido para pasta (não use / \\ : * ? \" < > | nem comece com ponto).")
        return name

    def clean_parent(self):
        parent = self.cleaned_data.get("parent")
        if parent and self.instance.pk:
            node = parent
            while node is not None:
                if node.pk == self.instance.pk:
                    raise forms.ValidationError("Uma pasta não pode ficar dentro dela mesma.")
                node = node.parent
        return parent


class VideoUploadForm(StyledFormMixin, forms.ModelForm):
    folder = FolderChoiceField(
        queryset=Folder.objects.all(), required=False, label="Pasta", empty_label="— Raiz —"
    )
    cover_mode = forms.ChoiceField(
        label="Capa", choices=Video.COVER_CHOICES, initial=Video.COVER_RANDOM, widget=forms.RadioSelect
    )
    cover_second = forms.FloatField(label="Segundo", required=False, min_value=0)
    cover_image = forms.ImageField(label="Imagem da capa", required=False)

    class Meta:
        model = Video
        fields = ["title", "description", "folder", "file", "is_featured"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "file": MultiSelectFileInput(attrs={"accept": "video/*"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["title"].required = False
        self.fields["title"].help_text = "Em branco = nome do arquivo. Com vários vídeos, cada um usa o nome do próprio arquivo."

    def clean_file(self):
        file = self.cleaned_data["file"]
        if Path(file.name).suffix.lower() not in settings.VIDEO_EXTENSIONS:
            raise forms.ValidationError("Formato de vídeo não suportado.")
        return file

    def clean(self):
        data = super().clean()
        mode = data.get("cover_mode")
        if mode == Video.COVER_UPLOAD and not data.get("cover_image"):
            self.add_error("cover_image", "Envie a imagem da capa.")
        if mode == Video.COVER_SECOND and data.get("cover_second") is None:
            self.add_error("cover_second", "Informe o segundo do frame.")
        if not data.get("title") and data.get("file"):
            data["title"] = Path(data["file"].name).stem.replace("_", " ")
        return data


class VideoEditForm(StyledFormMixin, forms.ModelForm):
    folder = FolderChoiceField(
        queryset=Folder.objects.all(), required=False, label="Pasta", empty_label="— Raiz —"
    )
    cover_image = forms.ImageField(label="Trocar capa por imagem", required=False)

    class Meta:
        model = Video
        fields = ["title", "description", "folder", "is_featured"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class PhotoUploadForm(StyledFormMixin, forms.Form):
    """Envio em lote: fotos, vídeos e ZIPs."""
    folder = FolderChoiceField(
        queryset=Folder.objects.all(), required=False, label="Pasta", empty_label="— Raiz —"
    )
    separate = forms.BooleanField(
        label="Separar em subpastas “Fotos” e “Vídeos”", required=False, initial=True,
        help_text="As pastas internas do ZIP são mantidas dentro de cada uma.",
    )


class PhotoEditForm(StyledFormMixin, forms.ModelForm):
    folder = FolderChoiceField(
        queryset=Folder.objects.all(), required=False, label="Pasta", empty_label="— Raiz —"
    )

    class Meta:
        model = Photo
        fields = ["title", "folder", "taken_at"]
        widgets = {"taken_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}
