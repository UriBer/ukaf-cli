"""Parse a Cursor usage CSV export. Every data row becomes one event."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ukaf.money import usd_to_micro
from ukaf.pricing import PriceCard, price_tokens
from ukaf.timeutil import parse_time

REQUIRED = (
    "Date",
    "Cloud Agent ID",
    "Automation ID",
    "Kind",
    "Model",
    "Max Mode",
    "Input (w/ Cache Write)",
    "Input (w/o Cache Write)",
    "Cache Read",
    "Output Tokens",
    "Total Tokens",
    "Cost",
)

# Labels that mean the invoice for this row is zero. Anything else must be a number.
ZERO_BILLED = {"", "included", "free"}


@dataclass(frozen=True)
class UsageEvent:
    row: int
    at: datetime
    agent_id: str | None
    automation_id: str | None
    kind: str
    model: str
    max_mode: bool
    cache_write: int
    input_tokens: int
    cache_read: int
    output_tokens: int
    total_tokens: int
    billed_micro: int
    cost_label: str
    list_micro: int
    non_fast_list_micro: int
    fast: bool
    priced_as: str
    used_default: bool
    long_context_list_micro: int
    non_fast_long_context_list_micro: int
    long_context_status: str
    long_context_assumption: str | None

    @property
    def on_demand(self) -> bool:
        return self.kind.strip().lower() == "on-demand" or self.billed_micro > 0


def load_usage(
    path: Path,
    card: PriceCard,
    *,
    team_token_rate: bool = False,
) -> list[UsageEvent]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path} has no header row")
        missing = [name for name in REQUIRED if name not in reader.fieldnames]
        if missing:
            raise ValueError(f"{path} is missing columns: {', '.join(missing)}")
        events: list[UsageEvent] = []
        for index, raw in enumerate(reader, start=2):
            events.append(_row(index, raw, card, team_token_rate))
    events.sort(key=lambda event: (event.at, event.row))
    return events


def _row(index: int, raw: dict[str, str | None], card: PriceCard, team_token_rate: bool) -> UsageEvent:
    def cell(name: str) -> str:
        value = raw.get(name)
        return "" if value is None else value.strip()

    cache_write = _int_tokens(cell("Input (w/ Cache Write)"))
    input_tokens = _int_tokens(cell("Input (w/o Cache Write)"))
    cache_read = _int_tokens(cell("Cache Read"))
    output_tokens = _int_tokens(cell("Output Tokens"))
    stated = cell("Total Tokens")
    if stated:
        total_tokens = _int_tokens(stated)
    else:
        total_tokens = cache_write + input_tokens + cache_read + output_tokens
    model = cell("Model") or "unknown"
    max_mode = cell("Max Mode").lower() in {"yes", "true", "1"}
    priced = price_tokens(
        card,
        model,
        cache_write=cache_write,
        input_tokens=input_tokens,
        cache_read=cache_read,
        output_tokens=output_tokens,
        max_mode=max_mode,
        team_token_rate=team_token_rate,
    )
    agent = cell("Cloud Agent ID") or None
    automation = cell("Automation ID") or None
    return UsageEvent(
        row=index,
        at=parse_time(cell("Date")),
        agent_id=agent,
        automation_id=automation,
        kind=cell("Kind") or "Unknown",
        model=model,
        max_mode=max_mode,
        cache_write=cache_write,
        input_tokens=input_tokens,
        cache_read=cache_read,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        billed_micro=_billed(cell("Cost")),
        cost_label=cell("Cost"),
        list_micro=priced.list_micro,
        non_fast_list_micro=priced.non_fast_list_micro,
        fast=priced.fast,
        priced_as=priced.priced_as,
        used_default=priced.used_default,
        long_context_list_micro=priced.long_context_list_micro,
        non_fast_long_context_list_micro=priced.non_fast_long_context_list_micro,
        long_context_status=priced.long_context_status,
        long_context_assumption=priced.long_context_assumption,
    )


def _int_tokens(value: str) -> int:
    if not value:
        return 0
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"not a token count: {value!r}") from exc
    if number != number.to_integral_value():
        raise ValueError(f"token count is not an integer: {value!r}")
    return int(number)


def _billed(value: str) -> int:
    if value.strip().lower() in ZERO_BILLED:
        return 0
    try:
        return usd_to_micro(Decimal(value))
    except InvalidOperation as exc:
        raise ValueError(f"cost {value!r} is neither Included, Free, nor a dollar amount") from exc
