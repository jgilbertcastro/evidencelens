"""Conservative dossier presentation for the three-verdict competition rubric."""
from pathlib import PurePosixPath
from collections import Counter
import re
from .direct_support import direct_table_match

VERDICTS = {"Supported":"Verified", "Not supported":"Contradicted",
            "Partially supported":"Cannot be assessed", "Cannot be assessed":"Cannot be assessed"}
CODE = {".r", ".py", ".ipynb", ".do", ".jl", ".m", ".sas", ".sps", ".rmd", ".qmd", ".sh", ".sql", ".rproj"}
DATA = {".csv", ".xlsx", ".xls", ".rda", ".rdata", ".rds", ".tsv", ".sav", ".dta", ".parquet", ".json"}
TABLE = {".csv", ".xlsx"}


def _suffix(p):
    return PurePosixPath(p).suffix.casefold()


def associate_unread(files, papers):
    """Assign excluded paths only within a unique closest article folder."""
    mapped = {p.article: [] for p in papers}
    unassigned = []
    for filename in sorted(files, key=str.casefold):
        if _suffix(filename) not in CODE | DATA:
            continue
        key = PurePosixPath(filename)
        scopes = [(len(PurePosixPath(p.article).parent.parts), p.article) for p in papers
                  if key.is_relative_to(PurePosixPath(p.article).parent)]
        rank = max((n for n,_ in scopes), default=-1)
        candidates = [article for n,article in scopes if n==rank and rank>0]
        if len(candidates)==1:
            mapped[candidates[0]].append(filename)
        else:
            unassigned.append(filename)
    return mapped, unassigned


def _location(ref):
    if not ref or not ref.get("file") or not ref.get("sha256"):
        return False
    return bool(ref.get("cells") or any(k in ref for k in ("page","line","sheet","section","row")))


def _short_claims(claims):
    """Build a short attributed description from numbered, located claims."""
    chunks, ids = [], []
    budget = 145
    for claim in claims[:5]:
        if not _location(claim.get("claim_source")):
            continue
        words = str(claim["statement"]).strip().split()
        if not words:
            continue
        sentence = " ".join(words[:min(27,budget)]).rstrip(".; ")
        chunks.append(sentence+("." if len(words)<=min(27,budget) else "\u2026"))
        ids.append(claim["id"])
        budget -= len(chunks[-1].split())
        if budget < 10:
            break
    return (("Los autores reportan lo siguiente: " + " ".join(chunks)) if chunks else
            "No se recuperaron afirmaciones con una cita localizable que permitan resumir el articulo.", ids)


def adjudicate(claim, paper_id):
    """Use one final-verdict policy in the browser and in collection audits."""
    original = claim.get("verdict")
    claim["preliminary_assessment"] = original
    source = _location(claim.get("claim_source"))
    evidence = [r for r in claim.get("evidence",[]) if _location(r)]
    claim["evidence"] = evidence
    numeric = claim.get("verification") == "deterministic_count" and claim.get("recalculated") is not None
    direct = direct_table_match(claim) if source and evidence else None
    if numeric and source and evidence:
        claim["verdict"] = VERDICTS.get(original,"Cannot be assessed")
        claim["verification_basis"] = "deterministic_recalculation"
    elif direct:
        claim["verdict"] = "Verified"
        claim["verification_basis"] = "direct_table_match"
        claim["direct_confirmation"] = direct
    else:
        claim["verdict"] = "Cannot be assessed"
        if not source or not evidence:
            claim["verification_basis"] = "insufficient_located_evidence"
        elif original=="Not supported":
            claim["verification_basis"] = "potential_conflict_needs_confirmation"
        elif original in {"Supported","Partially supported"}:
            claim["verification_basis"] = "reported_support_not_reproduced"
        else:
            claim["verification_basis"] = "insufficient_evidence"
    claim["citation_paper_id"] = paper_id


def finalize(report, unparsed):
    """Recognize matched table values without reporting them as reproduction."""
    claims = report["claims"]
    for claim in claims:
        adjudicate(claim, report["paper_id"])
    report["summary"],report["summary_claim_ids"] = _short_claims(claims)
    report["summary_sources"] = [c["claim_source"] for c in claims if c["id"] in report["summary_claim_ids"]]
    reproduced = [c["id"] for c in claims if c["verdict"] == "Verified"
                  and c["verification_basis"] == "deterministic_recalculation"]
    directly_confirmed = [c["id"] for c in claims if c["verification_basis"] == "direct_table_match"]
    contradicted = [c["id"] for c in claims if c["verdict"] == "Contradicted"]
    pending = [c["id"] for c in claims if c["verdict"] == "Cannot be assessed"]
    tables = list(dict.fromkeys([p for p in report.get("support_files",[]) if _suffix(p) in DATA]+
                                 [p for p in unparsed if _suffix(p) in DATA]))
    code = [p for p in unparsed if _suffix(p) in CODE]
    observed = [c["id"] for c in claims if c.get("evidence_scope") == "supplementary_table"]
    report["data_and_code_check"] = {
        "data_files":[{"file":p,"status":"not_parsed" if p in unparsed else "inventoried"} for p in tables],
        "code_files":[{"file":p,"status":"not_run","reason":"El codigo suministrado no se ejecuta automaticamente."} for p in code],
        "reproduced_claim_ids":reproduced, "directly_confirmed_claim_ids":directly_confirmed,
        "recalculation_mismatch_ids":contradicted,
        "claims_with_supplementary_table_rows":observed,
        "not_assessed_claim_ids":pending,
        "code_status":"not_run" if code else "not_detected",
        "scope":"Lectura de texto y muestreo de tablas; no inspeccion visual completa ni ejecucion de codigo."
    }
    engine_notes = report.get("reporting_gaps",[])
    report["processing_limitations"] = list(engine_notes)
    report["reporting_gaps"] = [
        {"claim_id":c["id"],"issue":"La cifra publicada no coincide con el recalculo.","source":c["claim_source"],"evidence":c["evidence"]}
        for c in claims if c["id"] in contradicted]
    report["missing_information"] = ([
        {"claim_id":c["id"],"needed":"Identificar la fuente y el procedimiento necesarios para comprobar el resultado.",
         "source":c.get("claim_source")} for c in claims if c["id"] in pending]
        or ([] if claims else [{"needed":"Hace falta una afirmacion principal con una cita recuperable."}]))
    report["recommendation"] = {
        "decision":"Major revision" if contradicted or pending or not claims else "Minor revision",
        "confidence":"Low" if pending or not claims else "Medium",
        "basis":"Recomendacion provisional limitada a reproducibilidad y trazabilidad, no a la validez cientifica global."
    }
    return report


def finish_synthesis(summary, reports):
    coverage = summary["coverage"]
    tally = Counter(c["verdict"] for d in reports for c in d["claims"])
    coverage["verdict_counts"] = {v:tally[v] for v in ("Verified","Contradicted","Cannot be assessed")}
    direct = sum(c.get("verification_basis") == "direct_table_match" for d in reports for c in d["claims"])
    coverage["direct_table_matches"] = direct
    coverage["verified_recalculations"] = tally["Verified"] - direct
    summary["overview"] = (f"{len(reports)} dossiers. {tally['Verified']} afirmaciones verificadas "
                           f"({direct} por cotejo directo, {tally['Verified'] - direct} por recálculo), "
                           f"{tally['Contradicted']} contradicciones comprobadas y {tally['Cannot be assessed']} no evaluables. "
                           "La busqueda de datos compartidos solo compara huellas identicas y las discrepancias se limitan a calculos comparables.")
    return summary

