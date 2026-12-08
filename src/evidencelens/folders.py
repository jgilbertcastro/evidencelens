"""Bounded local directory upload. Manifest names are metadata, never disk paths."""
import json
from pathlib import Path

from .archive import MAX_SELECTED, member_limit
from .formats import SUFFIXES

MAX_FILES = 500
MAX_MANIFEST = 2 * 1024 * 1024


def unpack_folder(body: Path, target: Path):
    with body.open("rb") as source:
        header = source.readline(16)
        if not header.endswith(b"\n") or not header[:-1].isdigit():
            raise ValueError("No se pudo leer la lista de archivos de la carpeta.")
        length = int(header)
        if not 1 <= length <= MAX_MANIFEST:
            raise ValueError("La lista de archivos supera el límite.")
        try:
            manifest = json.loads(source.read(length))
        except (UnicodeError, ValueError, RecursionError):
            raise ValueError("La lista de archivos no es válida.") from None
        if not isinstance(manifest, list) or not 1 <= len(manifest) <= MAX_FILES:
            raise ValueError("Selecciona entre 1 y 500 documentos compatibles.")
        names, specs = {}, []
        seen = set()
        for item in manifest:
            if not isinstance(item, dict):
                raise ValueError("La lista de archivos no es válida.")
            name, size = item.get("path"), item.get("size")
            if not isinstance(name, str) or not 1 <= len(name) <= 1024 or "\\" in name or any(
                    p in {"", ".", ".."} or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in p)
                    for p in name.split("/")):
                raise ValueError("La carpeta contiene un nombre de archivo no permitido.")
            suffix = Path(name.rsplit("/", 1)[-1]).suffix.lower()
            if suffix not in SUFFIXES or type(size) is not int or size < 0:
                raise ValueError("La lista de archivos no es válida.")
            if size > member_limit(name):
                raise ValueError(f"{name.rsplit('/', 1)[-1]} supera el límite de {member_limit(name)//(1024*1024)} MB.")
            if name in seen:
                raise ValueError("La carpeta contiene rutas duplicadas.")
            seen.add(name)
            specs.append((name, suffix, size))
        total = sum(size for _, _, size in specs)
        if total > MAX_SELECTED:
            raise ValueError("La carpeta supera 512 MB de documentos compatibles.")
        if body.stat().st_size - source.tell() != total:
            raise ValueError("La cantidad de bytes no coincide con lo seleccionado.")
        for index, (name, suffix, size) in enumerate(specs, 1):
            identifier = f"doc-{index:03}"
            folder = target / identifier
            folder.mkdir()
            names[identifier] = name
            with (folder / ("paper" + suffix)).open("xb") as out:
                while size:
                    chunk = source.read(min(size, 256 * 1024))
                    if not chunk:
                        raise ValueError("Se interrumpió la carga de un documento.")
                    out.write(chunk)
                    size -= len(chunk)
        return names
