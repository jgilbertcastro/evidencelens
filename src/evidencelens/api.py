"""Local viewer and import endpoint; originals and artifacts stay on disk."""
import asyncio
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .engine import review, write_json
from .audit import audit_collection
from .competition import adjudicate
from .report import write_report
from .scan import DEFAULT_MODEL
from .archive import inventory, extract_member, member_limit, MAX_SELECTED, ZIP_LIMIT, FILE_LIMIT
from .formats import SUFFIXES
from .folders import MAX_MANIFEST, unpack_folder
from .storage import clear_results
from pydantic import BaseModel, Field

RUN_ID = re.compile(r"[0-9a-f]{32}")
SIMPLE_NAME = re.compile(r"[^a-zA-Z0-9._-]+")

class Selection(BaseModel):
    paths: list[str] = Field(min_length=1, max_length=12)


def make_app(results: Path, assets: Path) -> FastAPI:
    app = FastAPI(title="EvidenceLens")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"])
    root = results.resolve()
    import_root = root / "imports"
    archives = root / "archives"
    exclusivity = asyncio.Lock()

    def check_origin(request):
        host = request.headers.get("host")
        if request.headers.get("x-evidencelens-import") != "1" or request.headers.get("origin") != "http://" + (host or ""):
            raise HTTPException(403, "Carga permitida solo desde el visor local")

    @app.post("/api/storage/clear")
    async def reset_storage(request: Request):
        check_origin(request)
        if request.headers.get("x-evidencelens-confirm") != "clear":
            raise HTTPException(400, "Confirma que quieres limpiar los datos de la aplicación.")
        if exclusivity.locked():
            raise HTTPException(409, "Espera a que termine el análisis antes de limpiar los datos.")
        async with exclusivity:
            try:
                await run_in_threadpool(clear_results, root)
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from None
            except OSError:
                raise HTTPException(500, "No se pudieron borrar todos los datos. Cierra cualquier informe abierto y vuelve a intentar.") from None
        return {"cleared": True}

    def archive_manifest(archive):
        if not RUN_ID.fullmatch(archive):
            raise HTTPException(404)
        directory = archives / archive
        index = directory / "index.json"
        if directory.is_symlink() or index.is_symlink() or not index.is_file():
            raise HTTPException(404, "Colección no encontrada")
        return directory, json.loads(index.read_text(encoding="utf-8"))

    @app.get("/api/archives/{archive}")
    def browse_archive(archive: str):
        _, index = archive_manifest(archive)
        return index

    def review_named(collection, names, output):
        summary = review(collection, output, model=os.getenv("EVIDENCELENS_WEB_MODEL") or None)
        summary["analysis_mode"] = "documents"
        for item in summary["dossiers"]:
            original = names.get(item["paper_id"]) if names else None
            path = output / item["dossier"]
            report = json.loads(path.read_text(encoding="utf-8"))
            if original:
                item["paper_id"] = report["paper_id"] = original
            for claim in report["claims"]:
                if original:
                    for ref in [claim["claim_source"], *claim["evidence"]]:
                        if ref["file"].startswith("paper."):
                            ref["file"] = original
                adjudicate(claim, report["paper_id"])
            write_json(path, report)
        write_json(output / "collection.json", summary)
        return summary

    @app.post("/api/archives/{archive}/audit")
    async def audit_archive(request: Request, archive: str):
        check_origin(request)
        if exclusivity.locked():
            raise HTTPException(409, "Ya hay una revisión en curso.")
        async with exclusivity:
            directory, _ = archive_manifest(archive)
            incoming = directory / "original.zip"
            if incoming.is_symlink() or not incoming.is_file():
                raise HTTPException(404, "ZIP original todavía no disponible.")
            run = uuid4().hex
            output = import_root / run
            model = os.getenv("EVIDENCELENS_WEB_MODEL") or DEFAULT_MODEL
            try:
                # Call the exact collection engine used by the CLI; no conversion to stand-alone files.
                summary = await run_in_threadpool(audit_collection, incoming, output, model)
                await run_in_threadpool(write_report, output)
            except (ValueError, OSError) as exc:
                await run_in_threadpool(shutil.rmtree, output, ignore_errors=True)
                raise HTTPException(422, str(exc)) from None
        return {"run": run, "paper_count": summary["paper_count"], "model": summary["model"]}

    @app.post("/api/folder/review")
    async def review_folder(request: Request):
        check_origin(request)
        if request.headers.get("content-type") != "application/octet-stream":
            raise HTTPException(415, "El formato de carga de la carpeta no es válido.")
        if exclusivity.locked():
            raise HTTPException(409, "Ya hay una revisión en curso.")
        async with exclusivity:
            with TemporaryDirectory(prefix="evidencelens-folder-") as tmp:
                staging = Path(tmp)
                body = staging / "selected.bin"
                collection_root = staging / "documents"
                collection_root.mkdir()
                size = 0
                with body.open("xb") as out:
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > MAX_SELECTED + MAX_MANIFEST + 16:
                            raise HTTPException(413, "La carpeta supera 512 MB de documentos compatibles.")
                        await run_in_threadpool(out.write, chunk)
                try:
                    names = await run_in_threadpool(unpack_folder, body, collection_root)
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from None
                run = uuid4().hex
                summary = await run_in_threadpool(review_named, collection_root, names, import_root / run)
                return {"run": run, **summary}

    @app.post("/api/archives/{archive}/review")
    async def review_archive(request: Request, archive: str, selection: Selection):
        check_origin(request)
        directory, index = archive_manifest(archive)
        approved = {f["path"]: f["size"] for f in index["files"]}
        selected = list(dict.fromkeys(selection.paths))
        if any(path not in approved for path in selected):
            raise HTTPException(422, "Un archivo no pertenece a esta colección")
        for path in selected:
            limit = member_limit(path)
            if approved[path] > limit:
                raise HTTPException(413, f"{path} supera {limit // (1024*1024)} MB; selecciona otro archivo o divídelo")
        if sum(approved[path] for path in selected) > MAX_SELECTED:
            raise HTTPException(413, "La selección supera 512 MB; procésala en tandas más pequeñas")
        if exclusivity.locked():
            raise HTTPException(409, "Ya hay una revisión en curso")
        async with exclusivity:
            with TemporaryDirectory(prefix="evidencelens-selection-") as tmp:
                collection = Path(tmp)
                names = {}
                for i, relative in enumerate(selected, 1):
                    folder = collection / f"doc-{i:03}"
                    folder.mkdir()
                    names[folder.name] = relative
                    try:
                        await run_in_threadpool(extract_member, directory / "original.zip", relative,
                                                folder / ("paper" + Path(relative).suffix.lower()))
                    except ValueError as exc:
                        raise HTTPException(422, str(exc)) from None
                run = uuid4().hex
                output = import_root / run
                summary = await run_in_threadpool(review_named, collection, names, output)
                return {"run": run, **summary}

    def read_json(name, run=None):
        if run and not RUN_ID.fullmatch(run):
            raise HTTPException(404)
        base = import_root / run if run else root
        file = base / name
        if base.is_symlink() or file.is_symlink() or not file.is_file():
            raise HTTPException(404, "Resultado todavía no disponible")
        try:
            return json.loads(file.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            raise HTTPException(422, "Archivo de resultados inválido") from None

    @app.get("/api/collection")
    def collection(run: str | None = None):
        return read_json("collection.json", run)

    @app.get("/api/dossiers/{dossier}")
    def dossier(dossier: str, run: str | None = None):
        if not re.fullmatch(r"dossier-[0-9]{4,8}\.json", dossier):
            raise HTTPException(404)
        return read_json(dossier, run)

    @app.post("/api/import")
    async def import_document(request: Request, filename: str):
        check_origin(request)
        ext = Path(filename).suffix.lower()
        if ext not in SUFFIXES | {".zip"}:
            raise HTTPException(415, "Elige PDF, TXT, CSV, XLSX, DOC, DOCX o ZIP")
        if exclusivity.locked():
            raise HTTPException(409, "Ya hay una importación en curso")
        async with exclusivity:
            if ext == ".zip":
                with TemporaryDirectory(prefix="evidencelens-zip-") as tmp:
                    incoming = Path(tmp) / "incoming.zip"
                    size = 0
                    with incoming.open("xb") as dst:
                        async for chunk in request.stream():
                            size += len(chunk)
                            if size > ZIP_LIMIT:
                                raise HTTPException(413, "El ZIP supera 256 MB")
                            dst.write(chunk)
                    archive = uuid4().hex
                    stage = archives / archive
                    stage.mkdir(parents=True, exist_ok=False)
                    try:
                        files = await run_in_threadpool(inventory, incoming)
                        await run_in_threadpool(shutil.move, str(incoming), str(stage / "original.zip"))
                        index = {"archive": archive, "name": filename[:160], "files": files}
                        write_json(stage / "index.json", index)
                    except (OSError, ValueError) as exc:
                        shutil.rmtree(stage, ignore_errors=True)
                        raise HTTPException(422, str(exc)) from None
                return index
            content = bytearray()
            async for chunk in request.stream():
                if len(content) + len(chunk) > FILE_LIMIT:
                    raise HTTPException(413, "El documento supera 20 MB")
                content.extend(chunk)
            if not content or (ext == ".pdf" and not content.startswith(b"%PDF-")):
                raise HTTPException(422, "El archivo está vacío o no parece un PDF válido")
            if ext == ".txt":
                try:
                    content.decode("utf-8-sig")
                except UnicodeDecodeError:
                    raise HTTPException(422, "El TXT debe usar UTF-8") from None
            name = SIMPLE_NAME.sub("-", Path(filename).stem).strip("._-")[:70] or "documento"
            if name.upper().split('.')[0] in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}:
                name = "documento-" + name
            run = uuid4().hex
            with TemporaryDirectory(prefix="evidencelens-upload-") as tmp:
                collection_root = Path(tmp)
                paper = collection_root / name
                paper.mkdir()
                (paper / ("paper" + ext)).write_bytes(content)
                summary = await run_in_threadpool(review_named, collection_root, None, import_root / run)
            return {"run": run, **summary}

    if assets.is_dir():
        app.mount("/", StaticFiles(directory=assets, html=True), name="viewer")
    return app
