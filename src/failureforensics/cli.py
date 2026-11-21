"""CLI local: serve, import (directo à base de dados, sem HTTP) e diagnose.

O CLI actua sobre a base de dados local do operador; não passa pela autenticação HTTP.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from failureforensics.config import get_settings
from failureforensics.db import make_engine, make_session_factory
from failureforensics.incidents.service import hook_for
from failureforensics.ingest.importer import import_payload
from failureforensics.ingest.types import IngestError
from failureforensics.semantic import load_semantic_map


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="failureforensics", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="arranca a API HTTP com uvicorn")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)

    imp = sub.add_parser("import", help="importa um ficheiro OTLP JSON ou simple")
    imp.add_argument("file", type=Path)

    ev = sub.add_parser("eval", help="corre a suite de fault injection e escreve o relatório")
    ev.add_argument("--out", type=Path, default=Path("docs/evaluation"))
    ev.add_argument("--workdir", type=Path, default=Path("runtime/eval"))
    return parser


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("failureforensics.api.server:app", host=args.host, port=args.port)
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    settings = get_settings()
    raw = args.file.read_bytes()
    if len(raw) > settings.max_import_bytes:
        print("ficheiro acima do limite", file=sys.stderr)
        return 2
    payload = json.loads(raw)
    engine = make_engine(settings.database_url)
    session = make_session_factory(engine)()
    try:
        results = import_payload(
            session,
            payload,
            source="cli",
            semantic_map=load_semantic_map(settings.semantic_map_path),
            after_persist=hook_for(settings),
        )
    except IngestError as exc:
        print(json.dumps({"errors": exc.errors}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    finally:
        session.close()
    print(json.dumps([r.__dict__ for r in results], ensure_ascii=False, indent=2))
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from failureforensics.evaluation.runner import run_evaluation

    result = run_evaluation(args.out, args.workdir)
    metrics = result["metrics"]
    print(
        json.dumps(
            {
                "cases": metrics["cases_total"],
                "errors": metrics["cases_errors"],
                "fp_rate": metrics["false_positive_rate"],
                "localization": metrics["localization_accuracy"],
            },
            indent=2,
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {"serve": cmd_serve, "import": cmd_import, "eval": cmd_eval}
    return handlers[args.command](args)
