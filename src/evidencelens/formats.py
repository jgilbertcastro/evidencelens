"""Bounded document extraction; no spreadsheet formula or Office macro execution."""
from itertools import islice
import os
import shutil
import subprocess
from xml.etree import ElementTree
from zipfile import ZipFile, BadZipFile

SUFFIXES = {".pdf", ".txt", ".csv", ".xlsx", ".doc", ".docx"}
OFFICE_LIMIT = 64 * 1024 * 1024
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def office_check(path):
    try:
        with ZipFile(path) as z:
            if len(z.infolist()) > 2000 or sum(f.file_size for f in z.infolist()) > OFFICE_LIMIT:
                raise ValueError("El documento de Office supera el límite interno")
    except BadZipFile as exc:
        raise ValueError("Documento de Office inválido") from exc


def extract_other(path):
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as reader:
            return [reader.read(200_000)]
    if suffix == ".docx":
        office_check(path)
        try:
            with ZipFile(path) as z:
                xml=z.read("word/document.xml")
            if b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():
                raise ValueError("Declaración XML no permitida")
            root=ElementTree.fromstring(xml)
        except (KeyError, BadZipFile, ElementTree.ParseError) as exc:
            raise ValueError("DOCX inválido") from exc
        return ["\n".join("".join(t.text or "" for t in p.iter(W+"t")) for p in root.iter(W+"p"))[:200_000]]
    if suffix == ".xlsx":
        from openpyxl import load_workbook
        from openpyxl.utils.exceptions import InvalidFileException
        office_check(path)
        try:
            workbook=load_workbook(path, read_only=True, data_only=True, keep_links=False)
            try:
                return ["\n".join("\t".join(str(v)[:300] if v is not None else "" for v in row)
                                   for row in islice(sheet.iter_rows(min_row=1,max_row=250,max_col=24,values_only=True),250))[:100_000]
                        for sheet in workbook.worksheets[:20]]
            finally:
                workbook.close()
        except (InvalidFileException, KeyError, BadZipFile, ElementTree.ParseError) as exc:
            raise ValueError("XLSX inválido") from exc
    if suffix == ".doc":
        exe=os.environ.get("EVIDENCELENS_ANTIWORD") or shutil.which("antiword")
        if not exe:
            raise ValueError("DOC antiguo requiere Antiword; también puedes guardar el documento como DOCX")
        output=subprocess.run([exe, str(path)], capture_output=True, check=True, timeout=35)
        return [output.stdout.decode("utf-8",errors="replace")[:200_000]]
    raise ValueError("Formato no disponible")
