"""Remove only EvidenceLens-generated records in its configured results directory."""
import re
import shutil
import stat
from pathlib import Path

RECORD_ID = re.compile(r"[0-9a-f]{32}")
REPORT = re.compile(r"(?:collection|dossier-[0-9]{4,8})\.(?:json|tmp)")


def mode_for(path: Path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("La limpieza no sigue enlaces ni carpetas redirigidas.")
    return info.st_mode


def clear_results(root: Path):
    if not root.exists() and not root.is_symlink():
        return
    if not stat.S_ISDIR(mode_for(root)):
        raise ValueError("La carpeta de resultados no es válida.")

    files, directories = [], []
    for entry in root.iterdir():
        if REPORT.fullmatch(entry.name):
            if not stat.S_ISREG(mode_for(entry)):
                raise ValueError("Un informe guardado no es un archivo válido.")
            files.append(entry)
        elif entry.name in {"archives", "imports"}:
            if not stat.S_ISDIR(mode_for(entry)):
                raise ValueError("El almacenamiento de la aplicación no es válido.")
            for record in entry.iterdir():
                if not RECORD_ID.fullmatch(record.name):
                    continue
                if not stat.S_ISDIR(mode_for(record)):
                    raise ValueError("Un registro guardado no es una carpeta válida.")
                directories.append(record)
    for record in directories:
        shutil.rmtree(record)
    for file in files:
        file.unlink()
