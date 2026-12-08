"""Collection observations from audited records, without semantic inference."""

from collections import Counter, defaultdict
from collections.abc import Iterable
import re

_SHA256 = re.compile(r"[0-9a-fA-F]{64}")
_VERDICTS = ("Supported", "Partially supported", "Not supported", "Cannot be assessed")


def _digest(record):
    digest = record.get("sha256")
    return digest.lower() if isinstance(digest, str) and _SHA256.fullmatch(digest) else None


def _reference_is_locatable(record):
    """A file hash alone is provenance, not a localized evidence reference."""
    return bool(_digest(record) and record.get("file") and
                (record.get("cells") or any(record.get(key) is not None
                 for key in ("line", "page", "sheet", "section", "row"))))


def synthesize(reports: Iterable[dict]) -> dict:
    """Summarize what was checked; absence of a match is not completeness."""
    reuses = defaultdict(lambda: defaultdict(set))
    count_groups = defaultdict(set)
    needed = set()
    stats = Counter()
    verdict_counts = Counter()

    for report in reports:
        paper = report["paper_id"]
        claims = report.get("claims", [])
        stats["paper_count"] += 1
        stats["papers_with_claims"] += bool(claims)
        if not claims:
            needed.add((paper, "", "No se registraron afirmaciones verificables para este artículo."))
        for message in report.get("reporting_gaps", []):
            if isinstance(message, str) and message.strip():
                needed.add((paper, "", message.strip()))

        for entry in report.get("datasets", []):
            digest, filename = _digest(entry), entry.get("file")
            if digest and isinstance(filename, str) and filename:
                reuses[digest][paper].add(filename)

        for claim in claims:
            stats["claim_count"] += 1
            claim_id = str(claim.get("id", ""))
            verdict = claim.get("verdict")
            verdict_counts[verdict if verdict in _VERDICTS else "Unknown"] += 1
            origin = claim.get("claim_source") or {}
            evidence = [ref for ref in claim.get("evidence", []) if _reference_is_locatable(ref)]
            has_origin = _reference_is_locatable(origin)
            stats["claims_with_evidence"] += bool(evidence)
            stats["claims_with_source"] += has_origin
            if not has_origin:
                needed.add((paper, claim_id, "Falta la ubicación verificable de la afirmación original."))
            if not evidence:
                needed.add((paper, claim_id, "Falta evidencia independiente con una ubicación verificable."))
            elif verdict == "Cannot be assessed":
                needed.add((paper, claim_id, "La evidencia localizada no basta para verificar esta afirmación."))

            stated, recalculated = claim.get("reported"), claim.get("recalculated")
            if type(stated) is not int or type(recalculated) is not int:
                continue
            sums = [ref for ref in evidence if ref.get("operation") == "sum" and ref.get("cells")]
            if sums:
                stats["claims_recalculated"] += 1
            for ref in sums:
                count_groups[(_digest(ref), recalculated)].add(
                    (paper, claim_id, stated, ref["file"]))

    reused = [
        {"sha256": digest, "papers": [
            {"paper_id": paper, "files": sorted(files)} for paper, files in sorted(by_paper.items())]}
        for digest, by_paper in sorted(reuses.items()) if len(by_paper) >= 2
    ]
    contradictions = []
    for (digest, recalculated), rows in sorted(count_groups.items()):
        if len({row[0] for row in rows}) < 2 or len({row[2] for row in rows}) < 2:
            continue
        contradictions.append({
            "kind": "participant_count_disagreement",
            "sha256": digest,
            "recalculated": recalculated,
            "reports": [{"paper_id": paper, "claim_id": claim_id, "reported": value, "file": filename}
                        for paper, claim_id, value, filename in sorted(rows)],
        })
    gaps = [{"paper_id": paper, **({"claim_id": claim} if claim else {}), "reason": reason}
            for paper, claim, reason in sorted(needed)]
    coverage = {key: stats[key] for key in (
        "paper_count", "papers_with_claims", "claim_count", "claims_with_source",
        "claims_with_evidence", "claims_recalculated")}
    coverage["verdict_counts"] = {key: verdict_counts[key] for key in (*_VERDICTS, "Unknown")}
    return {"reused_datasets": reused, "contradictions": contradictions,
            "evidence_needed": gaps, "coverage": coverage}
