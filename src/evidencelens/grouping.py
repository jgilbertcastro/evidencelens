"""Group local documents without guessing across ambiguous folders."""
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import os
import re
import stat

from .formats import SUFFIXES

ARTICLE_EXTS = {".pdf", ".docx", ".doc", ".txt"}
TABLE_EXTS = {".csv", ".xlsx"}
SUPPLEMENT = re.compile(r"(?:^|[_ .-])(?:supp(?:lement(?:al|ary)?)?\d*|appendix|anexo|readme|license|licence|data dictionary|protocol|cover letter)(?:$|[_ .-])", re.I)
SUPPORT_DIR = re.compile(r"^(?:supp(?:lement(?:al|ary)?s?)?|appendices|appendix|anexos?|support(?:ing)?(?:[ _-]+(?:data|materials?|files?))?|data|datasets?)(?:[ _-]+(?:files?|data|materials?|[0-9]+))*$", re.I)
MAIN_STEMS = {"paper", "article", "manuscript", "articulo", "artículo"}
RANK = {".pdf": 0, ".docx": 1, ".doc": 2, ".txt": 3}


@dataclass
class Paper:
    identifier: str
    article: str
    support: list[str]


def files_under(root, suffixes=SUFFIXES):
    found = {}
    errors = []

    def warning(exc):
        errors.append(f"Directorio no accesible: {getattr(exc, 'filename', None) or exc}")

    def linked(path):
        info = path.lstat()
        return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)

    for dirname, directories, filenames in os.walk(root, followlinks=False, onerror=warning):
        folder = Path(dirname)
        for name in directories[:]:
            try:
                blocked = name.startswith(".") or name == "__MACOSX" or linked(folder / name)
            except OSError as exc:
                warning(exc)
                blocked = True
            if blocked:
                directories.remove(name)
        for name in filenames:
            path = folder / name
            if name.startswith(".") or path.suffix.lower() not in suffixes:
                continue
            try:
                if linked(path) or not path.is_file():
                    continue
            except OSError as exc:
                warning(exc)
                continue
            found[path.relative_to(root).as_posix()] = path
    return found, errors


def grouping(files, manifest=None):
    if manifest is not None:
        config = json.loads(manifest.read_text(encoding="utf-8-sig"))
        if not isinstance(config, dict) or not isinstance(config.get("papers"), list) or not config["papers"]:
            raise ValueError("El manifiesto debe contener una lista no vacía «papers».")
        papers, known = [], set()
        for row in config["papers"]:
            if not isinstance(row, dict):
                raise ValueError("Entrada de artículo inválida en el manifiesto.")
            article, support = row.get("article"), row.get("support", [])
            if (not isinstance(article, str) or article not in files or article in known
                    or PurePosixPath(article).suffix.lower() not in ARTICLE_EXTS or not isinstance(support, list)
                    or any(not isinstance(f, str) or f not in files or f == article for f in support)):
                raise ValueError("El manifiesto contiene archivos ausentes, repetidos o rutas no reconocidas.")
            known.add(article)
            papers.append(Paper(article, article, list(dict.fromkeys(support))))
        return papers, [], sorted(set(files) - {p.article for p in papers} - {f for p in papers for f in p.support})

    candidates = {}
    for relative in sorted(files, key=lambda n:(n.casefold(), n)):
        p = PurePosixPath(relative)
        suffix = p.suffix.lower()
        if suffix not in ARTICLE_EXTS or SUPPLEMENT.search(p.stem):
            continue
        key = (p.parent, p.stem.casefold())
        if key not in candidates or RANK[suffix] < RANK[PurePosixPath(candidates[key]).suffix.lower()]:
            candidates[key] = relative
    # A TXT next to a substantive article is typically a note, not a second paper.
    full_folders = {PurePosixPath(n).parent for n in candidates.values() if PurePosixPath(n).suffix.lower() != ".txt"}
    articles = [n for n in candidates.values() if PurePosixPath(n).suffix.lower() != ".txt"
                or PurePosixPath(n).parent not in full_folders or PurePosixPath(n).stem.casefold() == "paper"]
    # Only a single, explicitly named primary in the direct folder authorizes
    # treating its named subdirectories as supplemental, not a second paper.
    mains = {PurePosixPath(n).parent for n in articles
             if PurePosixPath(n).stem.casefold() in MAIN_STEMS}
    anchors = {parent for parent in mains
               if sum(PurePosixPath(n).parent == parent for n in articles) == 1}
    def nested_support(n):
        path = PurePosixPath(n)
        if path.stem.casefold() in MAIN_STEMS:
            return False
        return any(parent in anchors and len(path.parts)-len(parent.parts) >= 2
                   and SUPPORT_DIR.fullmatch(path.parts[len(parent.parts)])
                   for parent in path.parents)
    articles = [n for n in articles if not nested_support(n)]
    papers = {n: Paper(n, n, []) for n in articles}
    warnings, unassigned = [], []
    for n in sorted(files, key=lambda name:(name.casefold(), name)):
        if n in papers:
            continue
        parent = PurePosixPath(n).parent
        for base in (parent, *parent.parents):
            in_scope = [p for p in papers.values() if PurePosixPath(p.article).is_relative_to(base)]
            # Never infer a root-level association for documents in different top-level folders.
            if str(base) == "." and str(parent) != "." and in_scope and all(
                    PurePosixPath(p.article).parts[0] != PurePosixPath(n).parts[0] for p in in_scope):
                break
            if len(in_scope) == 1:
                in_scope[0].support.append(n)
                break
            if len(in_scope) > 1:
                warnings.append(f"Respaldo no asignado por ambigüedad: {n}. Indica su artículo con --manifest.")
                unassigned.append(n)
                break
        else:
            unassigned.append(n)
            continue
        if n not in unassigned and not any(n in p.support for p in papers.values()):
            unassigned.append(n)
    if not papers:
        raise ValueError("No encontré artículos principales en la colección.")
    return list(papers.values()), warnings, unassigned
