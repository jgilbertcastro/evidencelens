"""Cross-platform read-only scan of a directory, with in-place document names."""
from datetime import datetime
import json
import os
from pathlib import Path
import stat
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4

from .archive import member_limit
from .engine import SCHEMA_VERSION, dossier, write_json
from .formats import SUFFIXES
from .inference import NoRedirect

LOCAL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen3-coder:30b-a3b-q4_K_M"


def require_model(model):
    if model.casefold().endswith((":cloud", "-cloud")):
        raise ValueError("El análisis sin internet requiere un modelo descargado, no un modelo cloud.")
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(LOCAL + "/api/tags", timeout=4) as response:
            models = json.load(response)["models"]
    except (OSError, ValueError, KeyError) as exc:
        raise ValueError("No se pudo conectar con Ollama local. Inicia Ollama y vuelve a intentar.") from exc
    if not any(item.get("name") == model and not item.get("remote_model") and not item.get("remote_host")
               for item in models):
        raise ValueError(f"{model} no está disponible en este Ollama. Usa --model con un nombre de 'ollama list'.")


def default_output():
    root = Path(os.environ.get("EVIDENCELENS_OUTPUT_ROOT") or (Path.home() / "EvidenceLens-results"))
    return root.expanduser().resolve() / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8])


def local_entry(path):
    info = path.lstat()
    return info if not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT else None


def scan_directory(directory, output, *, model, progress=lambda *_: None):
    root, target = directory.expanduser().resolve(strict=True), output.expanduser().resolve()
    if not root.is_dir():
        raise ValueError("La ruta de entrada debe ser una carpeta.")
    if target == root or root in target.parents or target in root.parents:
        raise ValueError("La salida debe estar fuera de la carpeta que se analiza. Indica una ruta con --out.")
    docs, issues = [], []
    skipped = 0

    def walk_error(exc):
        issues.append(f"No se pudo leer una subcarpeta: {exc}")

    for parent, dirs, files in os.walk(root, followlinks=False, onerror=walk_error):
        folder = Path(parent)
        for name in dirs[:]:
            try:
                info = local_entry(folder / name)
            except OSError as exc:
                walk_error(exc)
                info = None
            if info is None or not stat.S_ISDIR(info.st_mode):
                dirs.remove(name)
                skipped += 1
        for name in files:
            path = folder / name
            if path.suffix.lower() not in SUFFIXES:
                skipped += 1
                continue
            try:
                info = local_entry(path)
            except OSError as exc:
                walk_error(exc)
                skipped += 1
                continue
            if info is None or not stat.S_ISREG(info.st_mode):
                skipped += 1
                continue
            docs.append((path, info.st_size))

    if not docs:
        raise ValueError("No se encontraron archivos PDF, TXT, CSV, XLSX, DOC o DOCX.")
    if model:
        require_model(model)
    if target.exists():
        if not target.is_dir() or any(target.iterdir()):
            raise ValueError("Para evitar sobrescribir resultados, --out debe apuntar a una carpeta vacía o nueva.")
    else:
        target.mkdir(parents=True, exist_ok=False)
    docs.sort(key=lambda item: item[0].relative_to(root).as_posix().casefold())
    outputs = []
    for idx, (path, size) in enumerate(docs, 1):
        relative = path.relative_to(root).as_posix()
        progress(idx, len(docs), relative)
        try:
            if size > member_limit(path.name):
                raise ValueError(f"Supera el límite de {member_limit(path.name) // (1024*1024)} MiB para este formato.")
            report = dossier(root, model, LOCAL, document=path)
        except (OSError, ValueError, RuntimeError, TypeError, KeyError, EOFError) as exc:
            report = {"schema_version": SCHEMA_VERSION, "claims": [], "reporting_gaps": [str(exc)]}
        report["paper_id"] = relative
        name = f"dossier-{idx:04}.json"
        write_json(target / name, report)
        outputs.append({"paper_id": relative, "dossier": name})
    summary = {"schema_version": SCHEMA_VERSION, "paper_count": len(outputs), "dossiers": outputs,
               "model": model, "skipped": skipped, "reporting_gaps": issues}
    write_json(target / "collection.json", summary)
    return summary
