"""Self-contained, offline HTML export of EvidenceLens JSON results."""
from collections import Counter
from html import escape
import json
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile

REPORT_NAME = "informe.html"
MARKER = "<!-- EvidenceLens: informe generado -->"
VERDICTS = {
    "Supported": ("Respaldada", "good"),
    "Partially supported": ("Respaldo parcial", "warn"),
    "Not supported": ("No respaldada", "bad"),
    "Cannot be assessed": ("No evaluable", "neutral"),
}
STYLE = """
:root{color-scheme:light;font:16px/1.5 system-ui,sans-serif;color:#10284a;background:#f5f9ff;--blue:#145be2;--line:#d9e5f6;--muted:#4d6381}
*{box-sizing:border-box}body{margin:0}main{width:min(1190px,100%);margin:auto;padding:clamp(14px,3vw,40px)}h1,h2,h3,h4,p{margin:0}p,li,h3,h4,blockquote{overflow-wrap:anywhere}
header{border:1px solid #ccdffc;padding:clamp(19px,4vw,43px);border-radius:20px;background:radial-gradient(ellipse at 95% 0%,#bcd8ff,transparent 55%),linear-gradient(110deg,#fff,#e9f2ff)}
header h1{font-size:clamp(2rem,5vw,3.4rem);letter-spacing:-.055em;line-height:1.1;margin:6px 0 9px}.eyebrow{color:#2459a2;letter-spacing:.13em;font-size:.72rem;font-weight:800}header p,.muted,footer{color:var(--muted)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(124px,1fr));gap:9px;margin:15px 0}.stats div,.card{background:#fff;border:1px solid var(--line);border-radius:12px}.stats div{padding:10px 13px}.stats b{font-size:1.48rem;display:block}.stats span{font-size:.8rem;color:var(--muted)}
.layout{display:grid;grid-template-columns:minmax(0,.9fr) minmax(0,2.2fr);gap:13px;align-items:start}.card{min-width:0;padding:14px;margin:0 0 10px}nav ul{padding-left:1.2em;margin-bottom:0}nav li{margin:4px 0}a{color:#0e52b9;text-underline-offset:3px}
summary{cursor:pointer;overflow-wrap:anywhere;font-weight:700}summary:focus-visible,a:focus-visible{outline:3px solid #4383e8;outline-offset:3px}.document{scroll-margin-top:12px}.document>summary{font-size:1.06rem;color:#164d9d}.open-note{font-size:.8rem;color:var(--muted);margin:0 0 8px}.path{font-size:.8rem;color:var(--muted);margin:7px 0 12px}
.claim{padding:12px;border:1px solid var(--line);border-radius:10px;margin:10px 0}.claim h3{font-size:1rem;margin:6px 0 9px}.badge{display:inline-block;padding:3px 8px;border-radius:99px;font-size:.78rem;font-weight:700}.good{background:#e6f8ef;color:#14603d}.warn{background:#fff0d3;color:#784f09}.bad{background:#ffeae8;color:#992e25}.neutral{background:#edf2fa;color:#425875}.notice{background:#fff6e9;color:#765016;border:1px solid #f3dfbb;border-radius:8px;padding:8px;margin:7px 0}.reference{border:1px solid var(--line);background:#f7faff;padding:9px;border-radius:8px;margin:6px 0}.reference p,.mono{overflow-wrap:anywhere}.reference blockquote{white-space:pre-wrap;margin:7px 0;border-left:3px solid #82aff0;padding-left:9px}.mono,pre{font: .8rem ui-monospace,monospace}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:450px;overflow:auto;background:#f7faff;padding:10px}
.comparison{gap:8px;display:grid;grid-template-columns:1fr 1fr;margin:8px 0}.comparison div{background:#eaf3ff;padding:8px;border-radius:8px}.comparison span,.comparison b{display:block}.comparison span{font-size:.82rem;color:var(--muted)}.table{max-height:200px;overflow:auto}table{border-collapse:collapse;width:100%;font-size:.84rem}th,td{padding:4px;text-align:left;border-bottom:1px solid var(--line)}h4{margin-top:10px}.raw{border-top:1px solid var(--line);padding-top:8px;margin-top:10px}footer{font-size:.8rem;margin:8px 0}
@media(max-width:710px){.layout{grid-template-columns:1fr}}
"""


def safe(value):
    return escape(str(value if value is not None else ""), quote=True)


def raw_json(data):
    return '<details class="raw"><summary>Ver JSON original</summary><pre>' + safe(json.dumps(data, ensure_ascii=False, indent=2)) + "</pre></details>"


def load_record(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Un archivo de resultados no es válido.")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Un archivo de resultados no contiene un objeto JSON.")
    return value


def reference(ref, excerpt=None):
    position = " · ".join(f"{label} {ref[key]}" for key, label in
        (("page", "Página"), ("sheet", "Hoja"), ("section", "Sección"), ("line", "Línea")) if ref.get(key) is not None)
    parts = ['<div class="reference"><p><b>' + safe(ref.get("file")) + "</b></p>"]
    details = [f"{label}: {ref[key]}" for key,label in
               (("sheet_name", "Pestaña"), ("cell_range", "Rango"), ("address", "Celda"),
                ("column", "Columna"), ("line_end", "Hasta línea"))
               if ref.get(key) is not None and (key != "line_end" or ref.get("line") != ref.get(key))]
    if details:
        position = " ? ".join(filter(None,[position,*details]))
    if position:
        parts.append('<p class="muted">' + safe(position) + "</p>")
    text = ref.get("excerpt") or excerpt
    if text:
        parts.append("<blockquote>" + safe(text) + "</blockquote>")
    if ref.get("cells"):
        parts.append('<div class="table" tabindex="0" aria-label="Celdas de evidencia"><table><thead><tr><th>Línea</th><th>Columna</th><th>Valor</th></tr></thead><tbody>')
        parts.extend("<tr>" + "".join("<td>" + safe(cell.get(key)) + "</td>" for key in ("line", "column", "value")) + "</tr>" for cell in ref["cells"])
        parts.append("</tbody></table></div>")
    if ref.get("sha256"):
        parts.append('<p class="mono muted">SHA-256: ' + safe(ref["sha256"]) + "</p>")
    return "".join(parts) + "</div>"


def finding(claim):
    rubric = {"Verified":("Verified","good"),"Contradicted":("Contradicted","bad")}
    status, tone = (VERDICTS | rubric).get(claim.get("verdict"), (claim.get("verdict", "Sin veredicto"), "neutral"))
    parts = [f'<article class="claim"><span class="badge {tone}">{safe(status)}</span><h3>{safe(claim.get("id"))} · {safe(claim.get("statement"))}</h3>']
    label = "Verificación numérica" if claim.get("verification") == "deterministic_count" else "Evaluación textual del modelo; no es un recálculo" if claim.get("verification") == "model_judgment" else ""
    if claim.get("verification_basis") == "direct_table_match":
        label = "Respaldo directo: la cifra coincide con la fuente; no se recalculó."
    if label:
        parts.append('<p class="muted">'+safe(label)+'</p>')
    if claim.get("reported") is not None:
        actual = claim.get("recalculated")
        parts.append('<div class="comparison"><div><span>Reportado</span><b>' + safe(claim["reported"]) +
                     '</b></div><div><span>Recalculado</span><b>' + safe("Sin verificar" if actual is None else actual) + "</b></div></div>")
    preliminary = claim.get("preliminary_assessment")
    if claim.get("verdict") == "Cannot be assessed" and preliminary in ("Supported","Partially supported","Not supported") and claim.get("evidence"):
        labels = {"Supported":"Indicio de respaldo","Partially supported":"Respaldo parcial","Not supported":"Posible contradicción"}
        parts.append('<p class="muted">' + safe(labels[preliminary]) + '; no equivale a una comprobación.</p>')
    parts.append("<h4>Afirmación original</h4>")
    original = claim.get("claim_source")
    if original:
        deterministic = claim.get("verification") != "model_judgment" and claim.get("reported") is not None
        parts.append(reference(original, claim.get("statement") if deterministic else None))
        if not (original.get("excerpt") or deterministic):
            parts.append('<p class="muted">Este análisis no guardó el texto literal del pasaje.</p>')
    else:
        parts.append('<p class="muted">No hay pasaje fuente guardado.</p>')
    parts.append("<h4>Evidencia de verificación</h4>")
    if claim.get("invalid_reference_rejected"):
        parts.append('<p class="notice">Se descartaron citas inválidas. El hallazgo quedó sin verificar.</p>')
    scope = {"article_only":"Solo texto del artículo", "supplementary_text":"Con texto suplementario",
             "supplementary_table":"Con fila de tabla suplementaria; no implica recálculo"}.get(claim.get("evidence_scope"))
    if scope:
        parts.append('<p class="muted">' + safe(scope) + '</p>')
    direct = claim.get("direct_confirmation")
    if direct:
        parts.append(reference(direct))
    evidence = claim.get("evidence", [])
    parts.extend(reference(ref) for ref in evidence)
    if not evidence:
        parts.append('<p class="muted">No hay evidencia independiente guardada.</p>')
    return "".join(parts) + "</article>"


def write_report(directory):
    root = directory.expanduser().resolve(strict=True)
    collection = load_record(root / "collection.json")
    documents = []
    for row in collection.get("dossiers", []):
        name = row["dossier"]
        if not re.fullmatch(r"dossier-[0-9]{4,8}\.json", name):
            raise ValueError("El nombre de un informe no es válido.")
        documents.append((row["paper_id"], load_record(root / name)))
    verdicts = Counter(claim.get("verdict") for _, doc in documents for claim in doc.get("claims", []))
    warnings = len(collection.get("reporting_gaps", [])) + sum(len(doc.get("reporting_gaps", [])) for _, doc in documents)
    counts = [("Documentos", len(documents)), ("Afirmaciones", sum(verdicts.values())),
              ("No respaldadas", verdicts["Not supported"] + verdicts["Contradicted"]), ("No evaluables", verdicts["Cannot be assessed"]), ("Avisos", warnings)]
    synthesis = collection.get("synthesis", {})
    run = collection.get("run", {})
    target = root / REPORT_NAME
    if target.exists() or target.is_symlink():
        info = target.lstat()
        if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("informe.html no es un archivo normal.")
        with target.open("rb") as old:
            if old.readline(256).rstrip() != MARKER.encode():
                raise ValueError("Se conservó el informe.html existente porque no es un informe generado por EvidenceLens.")
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, prefix=".informe-", suffix=".tmp", delete=False) as f:
            temporary = Path(f.name)
            f.write(MARKER + '\n<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>EvidenceLens | Informe de auditoría</title><style>' + STYLE + '</style></head><body><main>')
            f.write('<header><span class="eyebrow">EVIDENCELENS / INFORME LOCAL</span><h1>Informe de auditoría</h1><p>Modelo: ' + safe(collection.get("model") or "Sin inferencia") + ' · Archivo autónomo, sin internet.</p></header><section class="stats" aria-label="Resumen del análisis">')
            for label, count in counts:
                f.write(f'<div><b>{count}</b><span>{safe(label)}</span></div>')
            f.write('</section>')
            if run:
                f.write('<p class="open-note">Tiempo de auditoría: '+safe(run.get("duration_seconds"))+' s · Costo de API externa: USD '+safe(run.get("external_api_cost_usd"))+'. No incluye electricidad.</p>')
            if synthesis:
                reuse=synthesis.get("reused_datasets",[])
                conflicts=synthesis.get("contradictions",[])
                needs=synthesis.get("evidence_needed",[])
                f.write('<section class="card"><h2>Resumen de la colección</h2><p class="muted">Reutilización comprobada por identidad exacta de archivos; no detecta cambios de formato o subconjuntos.</p>')
                if synthesis.get("overview"):
                    f.write("<p>"+safe(synthesis["overview"])+"</p>")
                for name, records in (("Datos reutilizados",reuse),("Discrepancias comparables",conflicts),("Evidencia pendiente",needs)):
                    f.write(f'<details class="raw"><summary>{safe(name)} · {len(records)}</summary>')
                    if records:
                        f.write('<ul>')
                        for record in records:
                            if name == "Evidencia pendiente":
                                content=f"{record.get('paper_id')}: {record.get('reason')}"
                            elif name == "Datos reutilizados":
                                content="; ".join(str(p.get("paper_id")) for p in record.get("papers", []))
                            else:
                                content="; ".join(f"{r.get('paper_id')} reportó {r.get('reported')}" for r in record.get("reports", []))
                            f.write('<li>'+safe(content)+'</li>')
                        f.write('</ul>')
                    else:
                        f.write('<p class="muted">No se registraron casos con los criterios aplicados.</p>')
                    f.write('</details>')
                f.write('</section>')
            for gap in collection.get("reporting_gaps", []):
                f.write('<p class="notice">' + safe(gap) + '</p>')
            if "skipped" in collection:
                f.write('<p class="open-note">Archivos o enlaces omitidos: ' + safe(collection["skipped"]) + '</p>')
            f.write('<div class="layout"><nav class="card" aria-label="Índice de documentos"><h2>Documentos</h2><ul>')
            for i, (path, _) in enumerate(documents, 1):
                f.write(f'<li><a href="#doc-{i}" title="{safe(path)}">{safe(str(path).replace(chr(92), "/").rsplit("/", 1)[-1])}</a></li>')
            f.write('</ul>' + raw_json(collection) + '</nav><section aria-label="Resultados por documento"><p class="open-note">Abre un documento para ver sus afirmaciones, evidencia y avisos.</p>')
            for i, (path, doc) in enumerate(documents, 1):
                name = str(path).replace(chr(92), "/").rsplit("/", 1)[-1]
                f.write(f'<details class="card document" id="doc-{i}"' + (' open' if i == 1 else '') +
                        f'><summary>{safe(name)} · Afirmaciones: {len(doc.get("claims", []))}</summary><p class="path">{safe(path)}</p>')
                if doc.get("summary"):
                    f.write('<h3>Resumen</h3><p>'+safe(doc["summary"])+'</p>')
                    if doc.get("summary_claim_ids"):
                        f.write('<p class="muted">Fuentes: '+safe(", ".join(doc["summary_claim_ids"]))+'</p>')
                if doc.get("support_files"):
                    f.write('<details class="raw"><summary>Archivos de respaldo · '+str(len(doc["support_files"]))+'</summary><ul>')
                    for item in doc["support_files"]:
                        f.write('<li>'+safe(item)+'</li>')
                    f.write('</ul></details>')
                if not doc.get("claims"):
                    f.write('<p class="muted">No se extrajeron afirmaciones verificables.</p>')
                for claim in doc.get("claims", []):
                    f.write(finding(claim))
                check = doc.get("data_and_code_check")
                if check:
                    f.write('<h4>Comprobación de datos y código</h4><p>'+safe(check["scope"])+'</p>')
                    f.write('<ul>')
                    for label,key in (("Confirmadas por cotejo directo","directly_confirmed_claim_ids"),("Recalculadas verificadas","reproduced_claim_ids"),("Recalculos con discrepancia","recalculation_mismatch_ids"),("Con citas a tablas","claims_with_supplementary_table_rows"),("No evaluables","not_assessed_claim_ids")):
                        f.write('<li>'+safe(label)+': '+safe(", ".join(check.get(key, [])) or "Ninguna")+'</li>')
                    for file in check["data_files"]:
                        state = "Inventariado" if file["status"] == "inventoried" else "No se pudo analizar este formato"
                        f.write('<li>'+safe(file["file"])+': '+safe(state)+'</li>')
                    for file in check["code_files"]:
                        f.write('<li>'+safe(file["file"])+': '+safe(file["reason"])+'</li>')
                    if not check["code_files"]:
                        f.write('<li>No se detectaron scripts compatibles para este artículo.</li>')
                    f.write('</ul>')
                if doc.get("missing_information"):
                    f.write('<h4>Información pendiente</h4><ul>')
                    for item in doc["missing_information"]:
                        f.write('<li>'+safe((item.get("claim_id","")+" "+item["needed"]).strip())+'</li>')
                    f.write('</ul>')
                if doc.get("processing_limitations"):
                    f.write('<h4>Límites de procesamiento</h4><ul>')
                    for item in doc["processing_limitations"]:
                        f.write('<li>'+safe(item)+'</li>')
                    f.write('</ul>')
                if doc.get("reporting_gaps"):
                    f.write('<h4>Problemas documentados</h4><ul>')
                    for gap in doc["reporting_gaps"]:
                        if isinstance(gap,dict):
                            text = gap["claim_id"]+": "+gap["issue"]
                        else:
                            text = gap
                        f.write('<li class="notice">' + safe(text) + '</li>')
                    f.write('</ul>')
                if doc.get("questions"):
                    f.write("<h4>Preguntas de seguimiento</h4><ul>")
                    for q in doc["questions"]:
                        f.write("<li>"+safe(q)+"</li>")
                    f.write("</ul>")
                if doc.get("recommendation"):
                    rec=doc["recommendation"]
                    f.write("<h4>Recomendación</h4><p>"+safe(rec.get("decision"))+"</p><p class='muted'>Confianza: "+safe(rec.get("confidence"))+"</p>")
                f.write(raw_json(doc) + '</details>')
            f.write('</section></div><footer>EvidenceLens · Los veredictos reflejan solo la evidencia registrada en este análisis.</footer></main></body></html>')
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target

