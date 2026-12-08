import argparse
import json
import os
import sys
from pathlib import Path
from .engine import review
from .report import write_report
from .scan import DEFAULT_MODEL, default_output, scan_directory


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and not argv[0].startswith("-") and argv[0] not in {"scan", "audit", "review", "report", "serve"}:
        argv.insert(0, "scan")
    parser = argparse.ArgumentParser(prog="evidencelens", usage='evidencelens "CARPETA" [--out RUTA] | evidencelens {scan,audit,review,report,serve} …')
    commands = parser.add_subparsers(dest="action", required=True)
    scan = commands.add_parser("scan", help="Analiza una carpeta y todas sus subcarpetas.")
    scan.add_argument("directory", type=Path)
    scan.add_argument("--out", type=Path, help="Carpeta nueva o vacía; por defecto ~/EvidenceLens-results.")
    selection = scan.add_mutually_exclusive_group()
    selection.add_argument("--model", default=os.getenv("EVIDENCELENS_WEB_MODEL") or DEFAULT_MODEL)
    selection.add_argument("--no-model", action="store_true", help="Solo comprobaciones sin inferencia.")
    audit = commands.add_parser("audit", help="Agrupa artículos con sus archivos de respaldo y audita la colección.")
    audit.add_argument("collection", type=Path, help="Carpeta o ZIP local.")
    audit.add_argument("--out", type=Path)
    audit.add_argument("--manifest", type=Path, help="JSON local con asociaciones explícitas de artículos y respaldos.")
    models = audit.add_mutually_exclusive_group()
    models.add_argument("--model", default=os.getenv("EVIDENCELENS_WEB_MODEL") or DEFAULT_MODEL)
    models.add_argument("--no-model", action="store_true", help="Prueba determinista sin Ollama.")
    cmd = commands.add_parser("review", help="Analiza una colección previamente estructurada.")
    cmd.add_argument("collection", type=Path)
    cmd.add_argument("--out", type=Path, required=True)
    cmd.add_argument("--model", help="Optional local Ollama model")
    cmd.add_argument("--ollama", default="http://127.0.0.1:11434")
    report = commands.add_parser("report", help="Genera un HTML desde los JSON de un análisis existente.")
    report.add_argument("directory", type=Path, help="Carpeta que contiene collection.json.")
    serve = commands.add_parser("serve")
    serve.add_argument("--results", type=Path, default=Path("resultados"))
    serve.add_argument("--assets", type=Path, default=Path("web/out"))
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.action == "serve":
        import uvicorn
        from .api import make_app
        if not args.assets.is_dir():
            parser.error("Frontend build not found; run npm ci and npm run build in web")
        uvicorn.run(make_app(args.results, args.assets),
                    host=os.getenv("EVIDENCELENS_LISTEN", "127.0.0.1"), port=args.port)
        return
    if args.action == "report":
        try:
            print(f"Informe HTML: {write_report(args.directory)}")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            parser.error(f"No se pudo generar el informe HTML: {exc}")
        return
    if args.action == "audit":
        from .audit import audit_collection
        output = args.out or default_output()
        try:
            result = audit_collection(args.collection, output, None if args.no_model else args.model,
                args.manifest, lambda idx,total,path:print(f"[{idx}/{total}] {path}",file=sys.stderr,flush=True))
            html = write_report(output)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            parser.error(str(exc))
        print(f"Artículos: {result['paper_count']} | Tiempo: {result['run']['duration_seconds']:.2f} s")
        print(f"Informe HTML: {html}")
        return
    if args.action == "scan":
        output = args.out or default_output()
        try:
            scanned = scan_directory(args.directory, output, model=None if args.no_model else args.model,
                progress=lambda idx, total, path: print(f"[{idx}/{total}] {path}", file=sys.stderr, flush=True))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(f"Documentos: {scanned['paper_count']} | Omitidos: {scanned['skipped']}")
        print(f"Resultados: {output.expanduser().resolve()}")
        try:
            print(f"Informe HTML: {write_report(output)}")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            parser.error(f"Se guardaron los JSON, pero no se pudo generar el HTML: {exc}")
        return
    try:
        result = review(args.collection, args.out, model=args.model, ollama=args.ollama)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False))
    try:
        print(f"Informe HTML: {write_report(args.out)}", file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(f"Se guardaron los JSON, pero no se pudo generar el HTML: {exc}")


if __name__ == "__main__":
    main()
