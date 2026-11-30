"""Armazenamento direto na biblioteca (pasta Privado).

- Arquivos ficam na pasta correspondente da biblioteca, com o nome original.
- Arquivos auxiliares (capas, miniaturas, prévias, temporários) ficam em .reelvault/
- Nada é apagado: exclusões vão para .lixeira/
"""
import re
from pathlib import Path

from django.core.files.storage import FileSystemStorage

INVALID_CHARS = re.compile(r'[\x00-\x1f/\\:*?"<>|]')


def clean_filename(name):
    """Mantém o nome original (com espaços e acentos), removendo só o que é perigoso."""
    name = INVALID_CHARS.sub("_", Path(str(name).replace("\\", "/")).name).strip().lstrip(".")
    return name[:200] or "arquivo"


class LibraryStorage(FileSystemStorage):
    def get_valid_name(self, name):
        return clean_filename(name)

    def get_available_name(self, name, max_length=None):
        """Em caso de nome repetido usa 'foto (2).jpg' em vez de sufixos aleatórios."""
        if not self.exists(name):
            return name
        path = Path(name)
        counter = 2
        while True:
            candidate = str(path.with_name(f"{path.stem} ({counter}){path.suffix}"))
            if not self.exists(candidate):
                return candidate
            counter += 1


def library_upload_to(instance, filename):
    """Envia o arquivo para a pasta real correspondente à pasta escolhida."""
    folder = getattr(instance, "folder", None)
    filename = clean_filename(filename)
    return f"{folder.rel_path}/{filename}" if folder else filename
