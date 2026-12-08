"""Conservative, literal numeric table cross-checks, distinct from reproduction."""
from decimal import Decimal, InvalidOperation
import re
import unicodedata

_NUMBER = re.compile(r"(?<![\w.])[-+]?(?:[0-9]{1,3}(?:[., \u00a0][0-9]{3})+|[0-9]+)(?:[.,][0-9]+)?(?:\s*(?:thousand|mil)\b)?(?:\s*%)?(?![\w.])", re.I)
_STOP = set("""a al all an as at be by de del el en for fue fueron had has have in is la las los of on
or para por se son the to un una was were with y participantscount study studied report reported
reports include includes included enroll enrolled recruited analyzed analysed registraron registra
registraron analizamos incluyo incluyeron analizo analizados muestra estudio reporta reporto muestra count
counts number numero personas persona people person total n value valor cifra grupo group sample size cases respectivos matched
cantidad figures entre sum suma recorded found observed observed equivalentes corresponds corresponde
results result resultado table tabla row fila equal igual level media promedio mean average
annual totaloverall overall between during over periodo period calendar metric medida year ano""".split())
_ALIASES = {
    **dict.fromkeys("patient patients paciente pacientes participant participants participante participantes subjects sujeto sujetos".split(), "participant"),
    **dict.fromkeys("deaths death muertos muertes muerte fallecimientos fallecimiento mortality mortalidad".split(), "death"),
    **dict.fromkeys("annual annually anual anuales anualmente".split(), "annual"),
}
_SCOPE = re.compile(r"^(?:cohort|cohorte|population|poblacion|group|grupo|arm|subgroup|subgrupo|year|ano|"
                    r"period|periodo|region|country|pais|location|lugar|sex|gender|sexo|age|edad|"
                    r"cause|causa|disease|enfermedad|diagnosis|diagnostico|condition|condicion|status|endpoint)\b")
_REJECT = re.compile(r"(?i)\b(?:greater|lower|higher|fewer|more|less|difference|increased?|"
                     r"decreased?|caused?|associated|compared|significant|versus|diferencia|aument[oó]|"
                     r"reduj[oó]|disminuy[oó]|caus[oó]|asociad[oa]|mayor|menor|versus|cada a[nñ]o|"
                     r"every year|each year|at least|at most|al menos|como m[aá]ximo)\b|[<>≤≥]")
_RATE = re.compile(r"\b(?:annual\w*|anual\w*|per year|a year|yearly|al ano|por ano|cada ano|muertes ano)\b")
_MEAN = re.compile(r"\b(?:mean|average|media|promedio)\b")
_DESCRIPTOR = {"metric", "measure", "indicator", "variable", "endpoint", "medida", "indicador", "concepto"}
_GENERIC = {"value", "valor", "n", "count", "counts", "number", "numero", "cantidad"}
_CATALOG = set("id identifier codigo code year ano row fila date fecha index indice p valor pvalue rank rango".split())
_UNKNOWN = set("all overall total general todos todas conjunto na none ninguno ninguna".split())


def _plain(value):
    text = unicodedata.normalize("NFKD", str(value).casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


def _words(value):
    text = _plain(value)
    text = re.sub(r"\b(?:kills?|killed|die|died|fallecen|fallecio|mata|matan|mato)\b", "death", text)
    text = _RATE.sub(" annual ", text)
    text = _NUMBER.sub(" ", text)
    return {_ALIASES.get(s, s) for s in re.findall(r"[a-z]+", text)
            if s not in _STOP and len(s) > 1}


def _numeric(token):
    # A single decimal, an explicitly grouped integer or a thousand-scale number.
    value = token.strip().casefold()
    pct = value.endswith("%")
    value = value.removesuffix("%").strip()
    scale = 1000 if re.search(r"\s*(?:thousand|mil)$", value) else 1
    value = re.sub(r"\s*(?:thousand|mil)$", "", value)
    if re.fullmatch(r"[-+]?\d{1,3}(?:[., \u00a0]\d{3})+", value):
        value = re.sub(r"[., \u00a0]", "", value)
    else:
        value = value.replace(",", ".")
    try:
        return Decimal(value) * scale, pct
    except InvalidOperation:
        return None


def direct_table_match(claim):
    """Confirm one precise stated value with a located, context-matched table cell."""
    # The model must already have judged this claim supported, not merely found a number.
    if claim.get("verification") != "model_judgment" or claim.get("verdict") != "Supported":
        return None
    statement = claim.get("statement", "")
    origin = claim.get("claim_source", {})
    if (not (origin.get("page") or origin.get("section")) or origin.get("role") != "article"
            or not origin.get("sha256") or _REJECT.search(statement)):
        return None
    values = [_numeric(m.group()) for m in _NUMBER.finditer(statement)]
    if len(values) != 1 or values[0] is None:
        return None
    value, percent = values[0]
    stated = _words(statement)
    if not stated or not stated <= _words(origin.get("excerpt", "")):
        return None
    if not any(stated <= _words(fragment) and values[0] in
               [_numeric(m.group()) for m in _NUMBER.finditer(fragment)]
               for fragment in re.split(r"(?<=[.!?;])\s+", origin.get("excerpt", ""))):
        return None
    plain = _plain(statement)
    annual = bool(_RATE.search(plain))
    mean = bool(_MEAN.search(plain))
    matches = []
    conflicts = False
    for ref in claim.get("evidence", []):
        if (ref.get("role") != "support" or not ref.get("table_anchor")
                or not ref.get("sha256") or not (ref.get("line") or ref.get("cell_range"))
                or ref.get("file") == origin.get("file")):
            continue
        fields = ref.get("table_fields", [])
        descriptions = [str(f.get("value", "")).strip() for f in fields
                        if _plain(f.get("label", "")) in _DESCRIPTOR]
        for field in fields:
            label, raw = str(field.get("label", "")).strip(), str(field.get("value", "")).strip()
            metric = descriptions[0] if _plain(label) in _GENERIC and len(descriptions) == 1 else label
            header = _plain(metric)
            key = _words(metric)
            if not key or key <= _CATALOG or _SCOPE.search(header):
                continue
            exact = _NUMBER.fullmatch(raw)
            if not exact or (parsed := _numeric(raw)) is None:
                continue
            number, cell_percent = parsed
            col_percent = "%" in metric or bool(re.search(r"\b(?:percent|porcentaje|pct)\b", header))
            key = key - {"percent", "porcentaje", "pct"}
            if (cell_percent or col_percent) != percent:
                continue
            if not (key - {"annual"}) or not key <= stated:
                continue
            cell_mean = bool(_MEAN.search(header))
            if annual != bool(_RATE.search(header)) or (mean and not cell_mean):
                continue
            if cell_mean and not mean and (not annual or re.search(r"\btotal\b", plain)):
                continue
            scope = set()
            scoped = True
            for other in fields:
                if other is field:
                    continue
                context_label = _plain(other.get("label", ""))
                if context_label in _DESCRIPTOR or not _SCOPE.search(context_label):
                    continue
                context_value = other.get("value", "")
                qualifiers = _words(context_value) - _UNKNOWN
                # A scope-constrained row cannot prove an unqualified assertion.
                if not qualifiers <= stated or any(_numeric(m.group()) not in values
                                                   for m in _NUMBER.finditer(str(context_value))):
                    scoped = False
                    break
                scope.update(qualifiers)
            if not scoped or not stated <= (key | scope):
                continue
            if number != value:
                conflicts = True
                continue
            matches.append({"file":ref["file"], "sha256":ref["sha256"],
                    **{k:ref[k] for k in ("line","line_end","sheet","sheet_name","row") if k in ref},
                    **{k:field[k] for k in ("column","address") if k in field},
                    "metric":metric, "value":raw, "excerpt":f"{metric}: {label} = {raw}"})
    return matches[0] if matches and not conflicts else None
