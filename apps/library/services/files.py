"""Operações no disco da biblioteca: lixeira, mover e renomear."""
import json
import logging
import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

BATCH_RE = re.compile(r"^[0-9]{8}-[0-9]{6}_[0-9a-f]{8}$")
META_FILE = ".origem.json"


def media_root():
    return Path(settings.MEDIA_ROOT)


def abs_path(rel):
    return media_root() / rel


def trash_root():
    return media_root() / settings.TRASH_DIR


def available_path(path):
    """'foto.jpg' -> 'foto (2).jpg' se já existir."""
    path = Path(path)
    if not path.exists():
        return path
    counter = 2
    while True:
        candidate = path.with_name(f"{path.stem} ({counter}){path.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def rel(path):
    return Path(path).relative_to(media_root()).as_posix()


# ---------------------------------------------------------------- Lixeira
def move_to_trash(rel_path):
    """Move arquivo ou pasta para .lixeira/<lote>/. Retorna True se moveu algo."""
    if not rel_path:
        return False
    src = abs_path(rel_path)
    if not src.exists():
        return False

    batch = trash_root() / f"{datetime.now():%Y%m%d-%H%M%S}_{uuid.uuid4().hex[:8]}"
    batch.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(batch / src.name))
    (batch / META_FILE).write_text(json.dumps({
        "path": Path(rel_path).as_posix(),
        "deleted_at": timezone.now().isoformat(),
        "is_dir": (batch / src.name).is_dir(),
    }, ensure_ascii=False))
    logger.info("Movido para a lixeira: %s", rel_path)
    return True


def _batch_dir(batch_id):
    if not BATCH_RE.match(batch_id or ""):
        raise FileNotFoundError(batch_id)
    batch = trash_root() / batch_id
    if not batch.is_dir():
        raise FileNotFoundError(batch_id)
    return batch


def _dir_size(path):
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def list_trash():
    items = []
    root = trash_root()
    if not root.is_dir():
        return items
    for batch in sorted(root.iterdir(), reverse=True):
        if not batch.is_dir() or not BATCH_RE.match(batch.name):
            continue
        try:
            meta = json.loads((batch / META_FILE).read_text())
        except (OSError, ValueError):
            continue
        item = batch / Path(meta["path"]).name
        if not item.exists():
            continue
        items.append({
            "id": batch.name,
            "name": item.name,
            "path": meta["path"],
            "is_dir": item.is_dir(),
            "size": _dir_size(item),
            "deleted_at": datetime.fromisoformat(meta["deleted_at"]),
        })
    return items


def restore_from_trash(batch_id):
    """Devolve o item ao caminho original (com sufixo se já existir algo lá)."""
    batch = _batch_dir(batch_id)
    meta = json.loads((batch / META_FILE).read_text())
    item = batch / Path(meta["path"]).name
    dest = available_path(abs_path(meta["path"]))
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(item), str(dest))
    shutil.rmtree(batch, ignore_errors=True)
    return rel(dest)


def purge_from_trash(batch_id):
    shutil.rmtree(_batch_dir(batch_id))


def empty_trash():
    count = 0
    for item in list_trash():
        shutil.rmtree(trash_root() / item["id"], ignore_errors=True)
        count += 1
    return count


# ---------------------------------------------------------------- Mover / renomear
def move_file_to_folder(field, folder):
    """Move o arquivo de um FileField para a pasta real de `folder` (None = raiz)."""
    current = abs_path(field.name)
    target_dir = abs_path(folder.rel_path) if folder else media_root()
    target_dir.mkdir(parents=True, exist_ok=True)
    if current.parent == target_dir:
        return field.name
    dest = available_path(target_dir / current.name)
    if current.exists():
        shutil.move(str(current), str(dest))
    field.name = rel(dest)
    return field.name


def rename_folder_on_disk(old_rel, new_rel):
    """Renomeia/move a pasta no disco e atualiza os caminhos no banco."""
    from ..models import Photo, Video

    if old_rel == new_rel:
        return
    src, dest = abs_path(old_rel), abs_path(new_rel)
    if dest.exists():
        raise FileExistsError(f"Já existe uma pasta em “{new_rel}”.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.exists():
        shutil.move(str(src), str(dest))
    else:
        dest.mkdir(parents=True, exist_ok=True)

    prefix = old_rel.rstrip("/") + "/"
    for model in (Video, Photo):
        for obj in model.objects.filter(file__startswith=prefix):
            obj.file.name = new_rel + "/" + obj.file.name[len(prefix):]
            obj.save(update_fields=["file"])
