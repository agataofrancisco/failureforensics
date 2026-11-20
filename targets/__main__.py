"""Corre um mini-alvo e escreve o trace OTLP/JSON.

Exemplo: `python -m targets minirag "pergunta" --faults empty_index,no_abstention`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from targets import miniagent, minigateway, minirag

TARGETS = {
    "minirag": minirag.app.run,
    "miniagent": miniagent.app.run,
    "minigateway": minigateway.app.run,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m targets", description=__doc__)
    parser.add_argument("target", choices=sorted(TARGETS))
    parser.add_argument("question")
    parser.add_argument("--faults", default="", help="lista separada por vírgulas")
    parser.add_argument("--sandbox", action="store_true", help="substitui tools mutáveis por stubs")
    parser.add_argument("--out", type=Path, default=None, help="ficheiro OTLP/JSON de saída")
    args = parser.parse_args(argv)
    result = TARGETS[args.target](args.question, args.faults or None, sandbox=args.sandbox)
    if args.out is not None:
        result.write(args.out)
    summary = {"service": result.service, "status": result.status, "answer": result.answer}
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
