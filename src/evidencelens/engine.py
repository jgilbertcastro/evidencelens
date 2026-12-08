"""Local prototype: deterministic counts for a documented synthetic layout."""
import csv
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from .inference import discover
from .formats import SUFFIXES, extract_other

SCHEMA_VERSION = "0.1"
CLAIM = re.compile(r"\b(?:total participants|total de participantes)\s*:\s*(\d+)\b", re.I)


def find_local(folder, relative):
    current = folder
    for part in relative.split("/"):
        current = current / part
        if current.is_symlink():
            return None
    return current if current.is_file() else None


def source(path, root, **location):
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {"file": path.relative_to(root).as_posix(), "sha256": digest, **location}


def pages(path):
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return [path.read_text(encoding="utf-8-sig")]
    if suffix != ".pdf":
        return extract_other(path)
    executable = shutil.which("pdftotext")
    if executable is None:
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError
        try:
            document = PdfReader(path)
            if len(document.pages) > 150:
                raise ValueError("This preview supports at most 150 PDF pages")
            return [page.extract_text() or "" for page in document.pages]
        except PyPdfError as exc:
            raise ValueError("PDF could not be read") from exc
    result = subprocess.run(
        [executable, "-layout", str(path), "-"],
        capture_output=True, check=True, timeout=45,
    )
    return result.stdout.decode("utf-8", errors="replace").split("\f")


def supporting_counts(table, folder):
    with table.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or reader.fieldnames.count("count") != 1:
            raise ValueError("expected exactly one count column")
        column = reader.fieldnames.index("count") + 1
        values, lines = [], []
        for row in reader:
            value = row.get("count") or ""
            if not re.fullmatch(r"[0-9]{1,12}", value):
                raise ValueError(f"invalid count at line {reader.line_num}")
            lines.append({"line": reader.line_num, "column": column, "value": int(value)})
            values.append(int(value))
    if not lines:
        raise ValueError("count table is empty")
    return sum(values), source(table, folder, cells=lines, operation="sum")


def dossier(folder, model=None, ollama="http://127.0.0.1:11434", *, document=None):
    errors = []
    claims = []
    blocks = {}
    article = document or next((p for ext in [".pdf", ".txt", *sorted(SUFFIXES-{".pdf",".txt"})]
                    if (p := find_local(folder, "paper" + ext))), None)
    try:
        if not article:
            raise ValueError("No compatible primary document found")
        extracted = pages(article)
        article_ref = source(article, folder)
        suffix = article.suffix.lower()
        loc_key = "page" if suffix == ".pdf" else ("sheet" if suffix == ".xlsx" else "section")
        table = find_local(folder, "data/cohort_counts.csv") if document is None else None
        if model:
            # Keep a bounded, even sample of pages for the initial integration.
            positions = range(len(extracted)) if len(extracted) <= 14 else (
                round(i * (len(extracted) - 1) / 13) for i in range(14)
            )
            for pos in positions:
                excerpt = extracted[pos].strip()
                if excerpt:
                    blocks[len(blocks) + 1] = {
                        **article_ref, loc_key: pos + 1, "excerpt": excerpt[:1600],
                    }
            if table:
                with table.open(encoding="utf-8-sig", errors="replace") as handle:
                    excerpt = handle.read(1600)
                blocks[len(blocks) + 1] = {**source(table, folder), "line": 1, "excerpt": excerpt}
        for page_no, page in enumerate(extracted, 1):
            for line_no, line in enumerate(page.splitlines(), 1):
                for match in CLAIM.finditer(line):
                    count = int(match.group(1))
                    claim = {
                        "id": f"C{len(claims)+1}", "reported": count,
                        "verdict": "Cannot be assessed", "evidence": [],
                        "verification": "deterministic_count",
                        "statement": line.strip(),
                        "claim_source": {**article_ref, loc_key: page_no, "line": line_no},
                    }
                    if table:
                        try:
                            actual, evidence = supporting_counts(table, folder)
                            claim.update(
                                recalculated=actual, evidence=[evidence],
                                verdict="Supported" if count == actual else "Not supported",
                            )
                        except (OSError, ValueError, csv.Error) as exc:
                            errors.append(f"Count table unavailable: {exc}")
                    else:
                        errors.append("Missing data/cohort_counts.csv for this check" if document is None else "La comprobación necesita datos de respaldo asociados al documento.")
                    claims.append(claim)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        errors.append(f"Could not extract article: {exc}")
    if model and blocks:
        try:
            for item in discover(blocks, model, ollama):
                claims.append({"id": f"C{len(claims)+1}", **item})
        except (ValueError, OSError, KeyError, TypeError) as exc:
            errors.append(f"Local model did not produce a valid review: {exc}")
    if not claims:
        errors.append("No verifiable claims extracted by this run")
    if article and article.suffix in {".csv", ".xlsx"} and not errors and not claims:
        errors.append("This table does not contain an explicit narrative claim")

    return {
        "schema_version": SCHEMA_VERSION, "paper_id": folder.name, "claims": claims,
        "reporting_gaps": errors, "mode": "deterministic-count-prototype",
    }


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def review(collection, output, *, model=None, ollama="http://127.0.0.1:11434"):
    root, target = collection.resolve(strict=True), output.resolve()
    if not root.is_dir():
        raise ValueError("Collection must be a directory")
    if target == root or root in target.parents or target in root.parents:
        raise ValueError("Output and collection must use separate directory trees")
    papers = sorted(p for p in root.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith("."))
    if not papers:
        raise ValueError("Collection contains no paper folders")
    target.mkdir(parents=True, exist_ok=True)
    outputs = []
    for index, paper in enumerate(papers, 1):
        name = f"dossier-{index:04}.json"
        write_json(target / name, dossier(paper, model, ollama))
        outputs.append({"paper_id": paper.name, "dossier": name})
    summary = {"schema_version": SCHEMA_VERSION, "paper_count": len(papers), "dossiers": outputs, "model": model}
    write_json(target / "collection.json", summary)
    return summary
