"""Interface de linha de comando do simulador/analisador."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from . import __version__
from .analyzer import Analysis, load_csv


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="painel-transportes-sap",
        description="Valida e analisa offline um inventário CSV fictício de transportes (sem conexão SAP).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (
        ("analyze", "Analisa reimportações suspeitas, RCs e ordem informada."),
        ("validate", "Valida cabeçalho e tipos do CSV, sem exibir findings."),
    ):
        cmd = sub.add_parser(command, help=help_text, description=help_text)
        cmd.add_argument("csv_file", type=Path, help="Caminho do arquivo CSV de entrada")
        cmd.add_argument("--format", choices=("text", "json"), default="text", help="Formato do relatório (padrão: text)")
        if command == "analyze":
            cmd.add_argument("--fail-on-findings", action="store_true", help="Retorna código 1 se houver findings (útil em CI).")
    return parser


def _report_dict(result: Analysis) -> dict:
    counts = Counter(f.severity for f in result.findings)
    return {
        "ok": result.ok,
        "summary": {
            "events": len(result.events),
            "findings": len(result.findings),
            "errors": counts.get("error", 0),
            "warnings": counts.get("warning", 0),
            "info": counts.get("info", 0),
        },
        "errors": result.errors,
        "warnings": result.warnings,
        "findings": [finding.as_dict() for finding in result.findings],
    }


def _print_text(result: Analysis, command: str) -> None:
    if result.errors:
        print("CSV INVÁLIDO")
        for error in result.errors:
            print(f"  ERRO: {error}")
        return
    if command == "validate":
        print(f"CSV válido: {len(result.events)} evento(s) lido(s).")
    else:
        counts = Counter(f.severity for f in result.findings)
        print("ANÁLISE OFFLINE — INVENTÁRIO INFORMADO PELO CSV")
        print(f"Eventos: {len(result.events)} | Findings: {len(result.findings)} "
              f"(erros: {counts.get('error', 0)}, avisos: {counts.get('warning', 0)}, "
              f"informativos: {counts.get('info', 0)})")
        if not result.findings:
            print("Nenhuma regra sinalizou findings; isso não comprova integridade do ambiente SAP.")
        for finding in result.findings:
            rows = ", ".join(map(str, finding.row_numbers)) or "—"
            print(f"[{finding.severity.upper()}] {finding.code} | {finding.request_id} | linhas {rows}\n  {finding.message}")
    for warning in result.warnings:
        print(f"AVISO DE DADO: {warning}")
    print("Observação: resultados são heurísticos; confirme no histórico/logs oficiais do STMS.")


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    result = load_csv(args.csv_file)
    if args.format == "json":
        print(json.dumps(_report_dict(result), ensure_ascii=False, indent=2))
    else:
        _print_text(result, args.command)
    if result.errors:
        return 2
    if args.command == "analyze" and args.fail_on_findings and result.findings:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
