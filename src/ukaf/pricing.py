"""List-price a usage row from the pricing table. Billed cost stays on the row."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from ukaf.money import usd_to_micro

PACKAGE_PRICING = Path(__file__).resolve().parent / "data" / "cursor.toml"


@dataclass(frozen=True)
class Rates:
    """USD per million tokens."""

    input: Decimal
    cache_write: Decimal
    cache_read: Decimal
    output: Decimal
    fast: bool
    non_fast: str | None
    priced_as: str
    note: str


@dataclass(frozen=True)
class PriceCard:
    models: dict[str, dict]
    aliases: dict[str, str]
    default: dict
    token_rate_per_mtok: Decimal
    token_rate_exempt: frozenset[str]
    native_prefixes: tuple[str, ...]

    def resolve(self, model: str) -> Rates:
        seen: list[str] = []
        name = model
        for _ in range(4):
            if name in self.models:
                raw = self.models[name]
                non_fast = raw.get("non_fast")
                return Rates(
                    input=_dec(raw["input"]),
                    cache_write=_dec(raw.get("cache_write", raw["input"])),
                    cache_read=_dec(raw["cache_read"]),
                    output=_dec(raw["output"]),
                    fast=bool(raw.get("fast", False)),
                    non_fast=str(non_fast) if non_fast else None,
                    priced_as=name,
                    note=str(raw.get("note") or ""),
                )
            if name in seen:
                break
            seen.append(name)
            aliased = self.aliases.get(name)
            if not aliased:
                break
            name = aliased
        raw = self.default
        return Rates(
            input=_dec(raw["input"]),
            cache_write=_dec(raw.get("cache_write", raw["input"])),
            cache_read=_dec(raw["cache_read"]),
            output=_dec(raw["output"]),
            fast=bool(raw.get("fast", False)) or _looks_fast(model),
            non_fast=None,
            priced_as="default",
            note=str(raw.get("note") or ""),
        )

    def eligible_for_token_rate(self, model: str, priced_as: str) -> bool:
        if priced_as in self.token_rate_exempt or model in self.token_rate_exempt:
            return False
        for prefix in self.native_prefixes:
            if model.startswith(prefix) or priced_as.startswith(prefix):
                return False
        return True


def default_pricing_path() -> Path:
    return PACKAGE_PRICING


def load_pricing(path: Path | None = None) -> PriceCard:
    file = path or PACKAGE_PRICING
    with file.open("rb") as handle:
        doc = tomllib.load(handle)
    rate = doc.get("token_rate") or {}
    exempt = rate.get("exempt") or []
    prefixes = rate.get("native_prefixes") or []
    return PriceCard(
        models=dict(doc.get("models") or {}),
        aliases={str(k): str(v) for k, v in (doc.get("aliases") or {}).items()},
        default=dict(doc["default"]),
        token_rate_per_mtok=_dec(rate.get("usd_per_mtok", "0")),
        token_rate_exempt=frozenset(str(x) for x in exempt),
        native_prefixes=tuple(str(x) for x in prefixes),
    )


@dataclass(frozen=True)
class Priced:
    list_micro: int
    non_fast_list_micro: int
    fast: bool
    priced_as: str
    used_default: bool
    note: str


def price_tokens(
    card: PriceCard,
    model: str,
    *,
    cache_write: int,
    input_tokens: int,
    cache_read: int,
    output_tokens: int,
    max_mode: bool,
    team_token_rate: bool,
) -> Priced:
    rates = card.resolve(model)
    listed = _tokens_usd(rates, cache_write, input_tokens, cache_read, output_tokens)
    if rates.fast and rates.non_fast:
        base = card.resolve(rates.non_fast)
        counter = _tokens_usd(base, cache_write, input_tokens, cache_read, output_tokens)
    else:
        counter = listed
    if max_mode:
        listed *= Decimal("1.2")
        counter *= Decimal("1.2")
    if team_token_rate and card.eligible_for_token_rate(model, rates.priced_as):
        volume = Decimal(cache_write + input_tokens + cache_read + output_tokens)
        extra = volume * card.token_rate_per_mtok / Decimal(1_000_000)
        listed += extra
        counter += extra
    return Priced(
        list_micro=usd_to_micro(listed),
        non_fast_list_micro=usd_to_micro(counter),
        fast=rates.fast,
        priced_as=rates.priced_as,
        used_default=rates.priced_as == "default",
        note=rates.note,
    )


def _tokens_usd(
    rates: Rates,
    cache_write: int,
    input_tokens: int,
    cache_read: int,
    output_tokens: int,
) -> Decimal:
    million = Decimal(1_000_000)
    return (
        Decimal(cache_write) * rates.cache_write
        + Decimal(input_tokens) * rates.input
        + Decimal(cache_read) * rates.cache_read
        + Decimal(output_tokens) * rates.output
    ) / million


def _dec(value: object) -> Decimal:
    return Decimal(str(value))


def _looks_fast(model: str) -> bool:
    name = model.lower()
    return "-fast" in name or name.endswith("fast")
