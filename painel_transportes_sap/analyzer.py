"""Validação e análise determinística de inventário CSV fictício de transportes.

Este módulo não se conecta ao SAP. Ele analisa somente eventos fornecidos em CSV.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, TextIO

REQUIRED_COLUMNS = (
    "request_id",
    "description",
    "owner",
    "source_system",
    "target_system",
    "import_status",
    "imported_at",
    "return_code",
    "sequence",
)
SUCCESS_STATUSES = {"imported", "success", "sucesso", "importado"}
KNOWN_STATUSES = SUCCESS_STATUSES | {
    "queued", "pending", "pendente", "waiting", "aguardando",
    "failed", "error", "erro", "skipped", "ignorado",
}


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    request_id: str
    message: str
    row_numbers: tuple[int, ...] = ()

    def as_dict(self) -> dict:
        return {
            "severity": self.severity,
            "code": self.code,
            "request_id": self.request_id,
            "message": self.message,
            "row_numbers": list(self.row_numbers),
        }


@dataclass(frozen=True)
class TransportEvent:
    request_id: str
    description: str
    owner: str
    source_system: str
    target_system: str
    import_status: str
    imported_at: datetime | None
    return_code: int | None
    sequence: int | None
    row_number: int

    @property
    def is_successful_import(self) -> bool:
        return self.import_status.casefold() in SUCCESS_STATUSES


@dataclass
class Analysis:
    events: list[TransportEvent]
    findings: list[Finding]
    errors: list[str]
    warnings: list[str]

    @property
    def ok(self) -> bool:
        return not self.errors


def _time_key(value: datetime | None) -> datetime:
    """Normaliza horários; timestamps sem fuso são tratados como UTC."""
    if value is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _parse_datetime(value: str, row_num: int, errors: list[str]) -> datetime | None:
    value = value.strip()
    if not value:
        return None
    try:
        # ISO 8601, incluindo timestamp com Z ou deslocamento horário.
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"Linha {row_num}: imported_at '{value}' não é data/hora ISO 8601 válida.")
        return None


def _parse_int(value: str, column: str, row_num: int, errors: list[str], *, optional: bool = True) -> int | None:
    value = value.strip()
    if not value and optional:
        return None
    try:
        return int(value)
    except ValueError:
        errors.append(f"Linha {row_num}: {column} '{value}' deve ser um número inteiro.")
        return None


def load_csv(source: str | Path | TextIO) -> Analysis:
    """Carrega e valida CSV UTF-8 (com ou sem BOM), retornando erros legíveis."""
    close_after = False
    if hasattr(source, "read"):
        handle = source  # type: ignore[assignment]
    else:
        handle = open(source, "r", encoding="utf-8-sig", newline="")
        close_after = True
    errors: list[str] = []
    warnings: list[str] = []
    events: list[TransportEvent] = []
    try:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            return Analysis([], [], ["CSV vazio ou sem cabeçalho."], [])
        # Normaliza espaços e BOM do cabeçalho sem ocultar colunas faltantes.
        reader.fieldnames = [str(name).strip().lstrip("\ufeff") for name in reader.fieldnames]
        missing = [column for column in REQUIRED_COLUMNS if column not in reader.fieldnames]
        if missing:
            return Analysis([], [], ["Colunas obrigatórias ausentes: " + ", ".join(missing)], [])
        for row_num, raw in enumerate(reader, start=2):
            if None in raw:
                errors.append(f"Linha {row_num}: há mais valores do que colunas no cabeçalho.")
                continue
            row = {key: (value or "").strip() for key, value in raw.items() if key is not None}
            request_id = row.get("request_id", "")
            if not request_id:
                errors.append(f"Linha {row_num}: request_id é obrigatório.")
                continue
            for col in ("source_system", "target_system", "import_status"):
                if not row.get(col):
                    errors.append(f"Linha {row_num}: {col} é obrigatório.")
            status = row.get("import_status", "")
            if status and status.casefold() not in KNOWN_STATUSES:
                warnings.append(f"Linha {row_num}: status '{status}' não reconhecido; será mantido como dado informativo.")
            rc = _parse_int(row.get("return_code", ""), "return_code", row_num, errors)
            seq = _parse_int(row.get("sequence", ""), "sequence", row_num, errors)
            imported_at = _parse_datetime(row.get("imported_at", ""), row_num, errors)
            events.append(TransportEvent(
                request_id=request_id,
                description=row.get("description", ""),
                owner=row.get("owner", ""),
                source_system=row.get("source_system", ""),
                target_system=row.get("target_system", ""),
                import_status=status,
                imported_at=imported_at,
                return_code=rc,
                sequence=seq,
                row_number=row_num,
            ))
    except (OSError, UnicodeError, csv.Error) as exc:
        errors.append(f"Não foi possível ler o CSV: {exc}")
    finally:
        if close_after:
            handle.close()
    findings = analyze_events(events) if not errors else []
    return Analysis(events, findings, errors, warnings)


def analyze_events(events: Iterable[TransportEvent]) -> list[Finding]:
    """Aplica regras simples e explícitas a registros validados."""
    events = list(events)
    findings: list[Finding] = []

    # RC 8/12 são tratados como erro severo/crítico no recorte demonstrativo.
    # RC 4 é aviso. Esta regra não substitui a interpretação do log STMS.
    for event in events:
        if event.return_code in (8, 12):
            findings.append(Finding(
                "error", "IMPORT_RC_ERROR", event.request_id,
                f"Retorno de importação RC {event.return_code}; verifique o log no SAP.",
                (event.row_number,),
            ))
        elif event.return_code == 4:
            findings.append(Finding(
                "warning", "IMPORT_RC_WARNING", event.request_id,
                "Retorno de importação RC 4; pode haver avisos a revisar no log.",
                (event.row_number,),
            ))

    by_request: dict[str, list[TransportEvent]] = defaultdict(list)
    for event in events:
        by_request[event.request_id].append(event)
    for request_id, group in by_request.items():
        successful = sorted(
            (event for event in group if event.is_successful_import),
            key=lambda e: (_time_key(e.imported_at), e.row_number),
        )
        if len(successful) > 1:
            findings.append(Finding(
                "info", "REIMPORT_SUSPECTED", request_id,
                f"Há {len(successful)} eventos marcados como importados/sucesso para esta request; possível reimportação/retorno, confirmar no histórico STMS.",
                tuple(event.row_number for event in successful),
            ))

    # A sequência é comparável somente dentro do mesmo destino e quando há
    # sequência + data/hora em todos os registros de importação bem-sucedidos.
    by_target: dict[str, list[TransportEvent]] = defaultdict(list)
    for event in events:
        if event.is_successful_import and event.sequence is not None and event.imported_at is not None:
            by_target[event.target_system.casefold()].append(event)
    for target, group in by_target.items():
        # Uma request repetida conta uma vez para comparar ordem; a repetição
        # continua visível separadamente como REIMPORT_SUSPECTED.
        first_event_by_request: dict[str, TransportEvent] = {}
        for event in group:
            current = first_event_by_request.get(event.request_id)
            if current is None or _time_key(event.imported_at) < _time_key(current.imported_at):
                first_event_by_request[event.request_id] = event
        by_sequence = sorted(first_event_by_request.values(), key=lambda e: (e.sequence, e.row_number))
        for earlier, later in zip(by_sequence, by_sequence[1:]):
            if earlier.sequence == later.sequence:
                continue
            # Igualdade de horário não prova inversão: reporta apenas inversão estrita.
            if _time_key(earlier.imported_at) > _time_key(later.imported_at):
                findings.append(Finding(
                    "warning", "ORDER_MISMATCH", later.request_id,
                    f"Possível inversão no destino {target.upper()}: sequência {later.sequence} ({later.request_id}) aparece antes da sequência {earlier.sequence} ({earlier.request_id}) no horário informado.",
                    (earlier.row_number, later.row_number),
                ))
    severity_order = {"error": 0, "warning": 1, "info": 2}
    return sorted(findings, key=lambda f: (severity_order.get(f.severity, 9), f.code, f.request_id, f.row_numbers))
