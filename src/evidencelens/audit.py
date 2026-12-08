"""Offline, bounded, evidence-first review of grouped scientific collections."""
from collections import Counter
from contextlib import nullcontext
import csv
import math
import re
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from time import perf_counter

from .archive import ZIP_LIMIT, MAX_SELECTED, inventory, member_limit, extract_member
from .engine import SCHEMA_VERSION, pages, source, supporting_counts, write_json
from .grouping import files_under, grouping, TABLE_EXTS
from .formats import office_check
from .inference import discover
from .scan import LOCAL, require_model
from .synthesis import synthesize
from .competition import CODE, DATA, TABLE, associate_unread, finalize, finish_synthesis

COUNT = re.compile(r"\b(?:total\s+(?:number\s+of\s+)?participants|total\s+de\s+participantes)\s*(?:[:=]|\bwas\b|\bfue\b)\s*(\d{1,12})(?![\d.,]\d)\b", re.I)
COUNT_TABLE = re.compile(r"^(?:cohort[_-]counts|conteo[_-]cohortes)\.(?:csv|xlsx)$", re.I)
PRIORITY = re.compile(r"result|participant|outcome|cohort|muestra|method|método|experiment|table|tabla|\d[.,%]", re.I)
MAX_PAPERS = 500
MAX_SUPPORT = 24


def read_source(path, root, pdf_warnings=None):
    if path.stat().st_size > member_limit(path.name):
        raise ValueError("El archivo supera el límite de lectura de su formato.")
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            return [handle.read(100_000)]
    if path.suffix.lower() == ".pdf" and pdf_warnings is not None:
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError

        pdf = PdfReader(path)
        if len(pdf.pages) > 150:
            raise ValueError("PDF supera 150 paginas.")
        text_pages = []
        for number, page in enumerate(pdf.pages, 1):
            try:
                text_pages.append(page.extract_text() or "")
            except PyPdfError:
                # Keep the parser limits and preserve the original page numbering.
                text_pages.append("")
                relative = path.relative_to(root).as_posix()
                pdf_warnings.append(
                    f"Se omitio la pagina {number} de {relative}: el lector PDF no pudo extraerla."
                )
        return text_pages
    return pages(path)


def quote_blocks(text_pages, ref, suffix, role):
    unit = "page" if suffix == ".pdf" else "sheet" if suffix == ".xlsx" else "section"
    for i, text in enumerate(text_pages, 1):
        lines = text.splitlines()
        stride = 1 if suffix == ".csv" else 4
        for start in range(0, len(lines), stride):
            chunk = lines[start:start + stride]
            snippet = "\n".join(chunk).strip()[:680]
            if snippet:
                yield {**ref, unit:i, "line":start+1, "line_end":start+len(chunk), "role":role, "excerpt":snippet}


def table_blocks(path, root):
    """Bounded row samples with source coordinates, never evaluated formulas."""
    if path.stat().st_size > member_limit(path.name):
        raise ValueError("Tabla supera el límite de lectura.")
    ref = source(path, root)
    def row_details(header, row, *, complete, address=None):
        fields = [{"label":str(label or "").strip(), "value":str(value).strip(), "column":col,
                   **({"address":address(col)} if address else {})}
                  for col, (label, value) in enumerate(zip(header, row), 1)
                  if value is not None and str(value).strip()]
        text = " | ".join(f"{field['label']} = {field['value']}" for field in fields)
        if not complete or not all(field["label"] for field in fields) or len(text) > 680:
            fields = []
        return text[:680], fields
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = csv.reader(handle)
            head = next(rows, [])
            for _ in range(180):
                start = rows.line_num + 1
                row = next(rows, None)
                if row is None:
                    break
                text, fields = row_details(head[:16], row[:16], complete=len(row) <= len(head) <= 16)
                if text:
                    yield {**ref, "line":start, "line_end":rows.line_num, "table_fields":fields,
                           "role":"support", "table_anchor":True, "excerpt":text}
        return
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter
    office_check(path)
    book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        for tab, sheet in enumerate(book.worksheets[:8], 1):
            rows = sheet.iter_rows(min_row=1, max_row=min(sheet.max_row or 181, 181),
                                   max_col=min(sheet.max_column or 16, 16), values_only=True)
            head = next(rows, ())
            for i, row in enumerate(rows, 2):
                text, fields = row_details(head, row, complete=bool(sheet.max_column and sheet.max_column <= 16),
                                           address=lambda col: f"{get_column_letter(col)}{i}")
                if text:
                    yield {**ref, "sheet":tab, "sheet_name":sheet.title, "row":i, "table_fields":fields,
                           "cell_range":f"A{i}:{get_column_letter(len(row))}{i}",
                           "role":"support", "table_anchor":True, "excerpt":text}
    finally:
        book.close()


def sample_blocks(blocks, n):
    if len(blocks) <= n:
        return blocks
    strong = [idx for idx, b in enumerate(blocks) if PRIORITY.search(b["excerpt"])]
    selected = {0, len(blocks)-1}
    for group, quota in ((strong, n//2), (range(len(blocks)), n)):
        k = min(len(group), quota)
        for i in range(k):
            if len(selected) >= n:
                break
            selected.add(group[round(i*(len(group)-1)/max(k-1,1))])
    return [blocks[i] for i in sorted(selected)]


def count_xlsx(table, root):
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter
    office_check(table)
    workbook = load_workbook(table, read_only=True, data_only=True, keep_links=False)
    try:
        if len(workbook.worksheets) != 1:
            raise ValueError("Se necesita una sola hoja en la tabla de cohortes.")
        ws = workbook.worksheets[0]
        rows = ws.iter_rows(values_only=True)
        first = next(rows, ())
        columns = [i for i,v in enumerate(first) if v == "count"]
        if len(columns) != 1:
            raise ValueError("Se necesita exactamente una columna «count».")
        col = columns[0]
        cells = []
        for i, row in enumerate(rows, 2):
            if i > 100001:
                raise ValueError("La tabla tiene más de 100 000 filas; no se calculó una suma parcial.")
            if all(x is None for x in row):
                continue
            value = row[col] if col < len(row) else None
            if type(value) not in (int, float) or not math.isfinite(value) or int(value) != value or not 0 <= value <= 999999999999:
                raise ValueError(f"Valor no entero o no disponible en {get_column_letter(col+1)}{i}.")
            cells.append({"line":i,"column":col+1,"value":int(value),"address":f"{get_column_letter(col+1)}{i}"})
        if not cells:
            raise ValueError("No hay filas de conteos.")
        return sum(c["value"] for c in cells), source(table, root, sheet=1, sheet_name=ws.title, cells=cells, operation="sum")
    finally:
        workbook.close()


def count_claims(text_pages, primary, suffix, tables, root, gaps):
    candidates = []
    for i, text in enumerate(text_pages, 1):
        for j, line in enumerate(text.splitlines(), 1):
            for match in COUNT.finditer(line):
                candidates.append((i, j, line.strip(), int(match[1])))
    if not candidates:
        return []
    actual, evidence = None, None
    if len(tables) != 1:
        gaps.append("El total declarado necesita una tabla de cohortes identificable y no ambigua.")
    else:
        table = tables[0]
        try:
            if table.stat().st_size > member_limit(table.name):
                raise ValueError("La tabla supera el límite local de lectura.")
            if table.suffix.lower() == ".csv":
                actual, evidence = supporting_counts(table, root)
            else:
                actual, evidence = count_xlsx(table, root)
        except (OSError, ValueError, TypeError, KeyError, csv.Error) as exc:
            gaps.append(f"No se pudo reproducir el total: {exc}")
    output = []
    for i,j,line,reported in candidates:
        loc = "page" if suffix == ".pdf" else "section"
        claim = {"statement":line,"reported":reported,"verdict":"Cannot be assessed",
                 "claim_source":{**primary,loc:i,"line":j,"excerpt":line},"evidence":[],
                 "verification":"deterministic_count"}
        if evidence is not None:
            claim.update(recalculated=actual, evidence=[evidence], verdict="Supported" if actual == reported else "Not supported")
        output.append(claim)
    return output


def audit_paper(paper, files, root, model):
    before = perf_counter()
    dossier = {"schema_version":SCHEMA_VERSION,"paper_id":paper.identifier,"article":paper.article,
               "support_files":paper.support,"claims":[],"datasets":[],"reporting_gaps":[]}
    gaps, claims = dossier["reporting_gaps"], dossier["claims"]
    primary = files[paper.article]
    suffix = primary.suffix.lower()
    for name in paper.support:
        p = files[name]
        if p.suffix.lower() in TABLE_EXTS:
            try:
                if p.stat().st_size <= member_limit(p.name):
                    dossier["datasets"].append(source(p, root))
                else:
                    gaps.append(f"Tabla omitida por tamaño: {name}.")
            except OSError as exc:
                gaps.append(f"No se pudo leer {name}: {exc}")
    try:
        text = read_source(primary, root, gaps)
        ref = source(primary, root)
        dossier["article_sha256"] = ref["sha256"]
        if not any(piece.strip() for piece in text):
            gaps.append("Sin texto extraíble; un PDF escaneado necesita OCR antes de la revisión.")
        tables = [files[n] for n in paper.support if COUNT_TABLE.fullmatch(PurePosixPath(n).name)]
        claims.extend(count_claims(text, ref, suffix, tables, root, gaps))
        if model:
            main_blocks = sample_blocks(list(quote_blocks(text, ref, suffix, "article")), 19)
            context = []
            for name in sorted(paper.support, key=lambda n:(PurePosixPath(n).suffix.lower() not in TABLE_EXTS,n))[:MAX_SUPPORT]:
                p = files[name]
                try:
                    blocks = table_blocks(p, root) if p.suffix.lower() in TABLE_EXTS else quote_blocks(
                        read_source(p, root, gaps), source(p, root), p.suffix.lower(), "support")
                    context.extend(sample_blocks(list(blocks),4))
                except Exception as exc:
                    gaps.append(f"No se pudo extraer respaldo {name}: {exc}")
            support_blocks = sample_blocks(context, 13)
            dossier["passage_coverage"] = {"selected_article":len(main_blocks),"selected_support":len(support_blocks),
                "support_files_considered":min(len(paper.support), MAX_SUPPORT),"sampled":True}
            block_list = main_blocks + support_blocks
            if main_blocks:
                try:
                    model_claims = discover(dict(enumerate(block_list,1)),model,LOCAL)
                    for item in model_claims:
                        # Keep separately worded judgments, but omit duplicates of exact deterministic claims.
                        if not any(item["statement"].casefold().strip() == c["statement"].casefold().strip() for c in claims):
                            claims.append(item)
                except Exception as exc:
                    gaps.append(f"El modelo local no completó este dossier: {exc}")
    except Exception as exc:
        gaps.append(f"No se pudo extraer el artículo: {exc}")
    for i, claim in enumerate(claims, 1):
        claim["id"] = f"C{i}"
    if not claims:
        gaps.append("No se extrajeron afirmaciones verificables.")
    verdicts = Counter(c["verdict"] for c in claims)
    recalculated = sum(c.get("recalculated") is not None for c in claims)
    dossier["summary"] = (
        f"Afirmaciones: {len(claims)}. Comprobaciones numéricas: {recalculated}. "
        f"Resultado: {verdicts['Supported']} respaldadas, {verdicts['Partially supported']} con respaldo parcial, "
        f"{verdicts['Not supported']} no respaldadas y {verdicts['Cannot be assessed']} no evaluables. "
        f"Los veredictos se limitan al material asociado y examinado."
    )
    dossier["recommendation"] = {
        "decision":"Revisar la discrepancia contra las fuentes antes de reutilizar el resultado." if verdicts["Not supported"]
                   else "Confirmar con una revisión humana y verificar la cobertura antes de reutilizar el resultado.",
        "confidence":"alta para el recálculo; no evalúa validez metodológica" if recalculated else "limitada; sin recálculo independiente"
    }
    dossier["questions"] = (["¿Qué filas, criterios de exclusión o denominadores explican la diferencia?"] if verdicts["Not supported"] else [])
    if gaps or verdicts["Cannot be assessed"]:
        dossier["questions"].append("¿Qué tablas, datos o métodos adicionales permitirían reproducir las afirmaciones no verificadas?")
    dossier["duration_seconds"] = round(perf_counter()-before, 4)
    return dossier


def audit_collection(incoming, out, model, manifest=None, progress=lambda *_:None):
    start = perf_counter()
    incoming, out = incoming.expanduser().resolve(strict=True), out.expanduser().resolve()
    is_zip = incoming.is_file() and incoming.suffix.lower() == ".zip"
    if not is_zip and not incoming.is_dir():
        raise ValueError("Indica una carpeta de colección o un ZIP local.")
    if out == incoming or incoming in out.parents or out in incoming.parents:
        raise ValueError("Elige una carpeta de salida separada de la colección.")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("La salida debe ser una carpeta nueva o vacía.")
    if is_zip and incoming.stat().st_size > ZIP_LIMIT:
        raise ValueError("El ZIP supera el límite de 256 MiB.")
    with (TemporaryDirectory(prefix="evidencelens-audit-") if is_zip else nullcontext()) as staging:
        warnings = []
        aux_types = (CODE | DATA) - TABLE
        if is_zip:
            root = Path(staging)
            entries = inventory(incoming)
            try:
                outside_parser = [e["path"] for e in inventory(incoming, suffixes=aux_types)]
            except ValueError as exc:
                if "No hay documentos compatibles" not in str(exc):
                    raise
                outside_parser = []
            if sum(e["size"] for e in entries) > MAX_SELECTED:
                raise ValueError("El material compatible del ZIP supera 512 MiB expandidos. Descomprímelo localmente y analiza la carpeta.")
            files = {}
            for item in entries:
                relative = item["path"]
                path = root.joinpath(*PurePosixPath(relative).parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    extract_member(incoming, relative, path)
                    files[relative] = path
                except ValueError as exc:
                    warnings.append(str(exc))
                    # Preserve coverage: an unreadable article still gets an explicit failure dossier.
                    if path.suffix.lower() not in TABLE_EXTS:
                        path.unlink(missing_ok=True)
                        files[relative] = path
        else:
            root = incoming
            files,warnings = files_under(root)
            outside_parser, metadata_warnings = files_under(root, suffixes=aux_types)
            warnings.extend(metadata_warnings)
        papers, grouping_warnings, unassigned = grouping(files,manifest)
        warnings.extend(grouping_warnings)
        inventory_by_paper, unassigned_extra = associate_unread(set(outside_parser)-set(files), papers)
        if len(papers) > MAX_PAPERS:
            raise ValueError("La colección supera 500 artículos. Sepárala en tandas o revisa el manifiesto.")
        if model:
            require_model(model)
        out.mkdir(parents=True, exist_ok=True)
        reports, indexes = [], []
        for i,paper in enumerate(papers,1):
            progress(i,len(papers),paper.identifier)
            report = finalize(audit_paper(paper,files,root,model),inventory_by_paper[paper.article])
            name = f"dossier-{i:04}.json"
            write_json(out/name,report)
            reports.append(report)
            indexes.append({"paper_id":paper.identifier,"dossier":name})
        summary = {"schema_version":SCHEMA_VERSION,"analysis_mode":"collection",
                   "paper_count":len(reports),"model":model,"dossiers":indexes,
                   "reporting_gaps":warnings,"unassigned_files":sorted(set(unassigned)|set(unassigned_extra)),
                   "synthesis":finish_synthesis(synthesize(reports),reports),
                   "run":{"duration_seconds":round(perf_counter()-start,4),"external_api_calls":0,
                          "external_api_cost_usd":0,"electricity_cost_usd":None,
                          "cost_note":"No incluye energía, tiempo de preparación ni hardware."}}
        write_json(out/"collection.json", summary)
        return summary
