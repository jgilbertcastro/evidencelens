"""Extract selected document types with bounded, local-only archive handling."""
from pathlib import Path, PurePosixPath
from stat import S_ISLNK
import re
from zipfile import ZipFile, BadZipFile

from .formats import SUFFIXES

ZIP_LIMIT=256*1024*1024
FILE_LIMIT=20*1024*1024
MAX_SELECTED=512*1024*1024

def member_limit(name):
    return (256 if Path(name).suffix.lower() == ".csv" else 64) * 1024 * 1024
NO_WINDOWS=re.compile(r'[<>:"|?*\x00-\x1f]')
RESERVED={"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}

def parts_for(name):
    path=PurePosixPath(name)
    raw=name.rstrip("/").split("/")
    if ("\\" in name or path.is_absolute() or
        any(not p or p in {".",".."} or p.endswith((".", " ")) or NO_WINDOWS.search(p)
            or p.split(".")[0].upper() in RESERVED for p in raw)):
        raise ValueError("El ZIP contiene una ruta no permitida")
    if len(raw)>14 or len(name)>180:
        raise ValueError("Una ruta del ZIP supera el límite")
    return raw


def inventory(archive: Path, suffixes=SUFFIXES):
    entries=[]
    seen=set()
    try:
        with ZipFile(archive) as z:
            if len(z.infolist())>3000:
                raise ValueError("El ZIP supera 3,000 entradas")
            for item in z.infolist():
                raw=parts_for(item.filename)
                if S_ISLNK(item.external_attr >> 16) or item.flag_bits & 1:
                    raise ValueError("No se permiten enlaces ni entradas cifradas")
                if item.is_dir() or raw[0]=="__MACOSX" or Path(raw[-1]).suffix.lower() not in suffixes:
                    continue
                path="/".join(raw)
                key=path.casefold()
                if key in seen:
                    raise ValueError("El ZIP contiene nombres de archivo duplicados")
                seen.add(key)
                entries.append({"path":path,"size":item.file_size})
    except (BadZipFile, NotImplementedError, RuntimeError) as exc:
        raise ValueError("No se pudo leer este ZIP") from exc
    if not entries:
        raise ValueError("No hay documentos compatibles dentro del ZIP")
    return sorted(entries,key=lambda e:e["path"].casefold())


def extract_member(archive: Path, name: str, output: Path):
    parts_for(name)
    limit=member_limit(name)
    try:
        with ZipFile(archive) as z:
            item=z.getinfo(name)
            if item.is_dir() or S_ISLNK(item.external_attr >> 16) or item.flag_bits & 1:
                raise ValueError("Entrada del ZIP no permitida")
            if item.file_size>limit:
                raise ValueError(f"{name} supera {limit // (1024*1024)} MB; analiza una versión dividida")
            with z.open(item) as src, output.open("xb") as dst:
                size=0
                while chunk:=src.read(256*1024):
                    size+=len(chunk)
                    if size>item.file_size or size>limit:
                        raise ValueError("El tamaño de una entrada no coincide")
                    dst.write(chunk)
                if size!=item.file_size:
                    raise ValueError("El tamaño de una entrada no coincide")
    except (BadZipFile, NotImplementedError, RuntimeError, KeyError, OSError) as exc:
        raise ValueError(f"No se pudo extraer {name}") from exc
