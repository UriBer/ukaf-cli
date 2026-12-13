"""List-price a usage row from the pricing table. Billed cost stays on the row."""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ukaf.money import usd_to_micro

PACKAGE_PRICING = Path(__file__).resolve().parent / "data" / "cursor.toml"
VENDOR_PRICING = Path(__file__).resolve().parent / "data" / "vendors.toml"


TOKEN_TYPES = ("input", "cache_write", "cache_read", "output")


@dataclass(frozen=True)
class LongContext:
    threshold_tokens: int
    threshold_basis: str
    multipliers: dict[str, Decimal]

    @classmethod
    def parse(cls, raw: dict) -> LongContext:
        threshold = raw.get("threshold_tokens")
        basis = raw.get("threshold_basis", "prompt")
        if type(threshold) is not int or threshold < 0:
            raise ValueError("long_context threshold_tokens must be a nonnegative integer")
        if basis not in ("prompt", "input"):
            raise ValueError("long_context threshold_basis must be prompt or input")
        try:
            multipliers = {kind: _dec(raw.get(kind, 1)) for kind in TOKEN_TYPES}
        except InvalidOperation as exc:
            raise ValueError("long_context multipliers must be numbers") from exc
        if any(not value.is_finite() or value < 1 for value in multipliers.values()):
            raise ValueError("long_context multipliers must be finite and at least 1")
        return cls(threshold, basis, multipliers)

    @property
    def assumption(self) -> str:
        cache = "includes" if self.threshold_basis == "prompt" else "excludes"
        return (
            f"The {self.threshold_basis} threshold basis counts uncached input and cache write and {cache} cache read."
        )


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
    long_context: LongContext | None = None
    long_context_applied: bool = False
    vendor: str | None = None
    source: str | None = None
    captured: str | None = None

    def token_cost(self, tokens: Mapping[str, int | Decimal], *, long_context: bool = False) -> Decimal:
        rule = self.long_context if long_context and not self.long_context_applied else None
        return sum(
            count * getattr(self, kind) * (rule.multipliers[kind] if rule else 1) for kind, count in tokens.items()
        ) / Decimal(1_000_000)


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
                    long_context=LongContext.parse(raw["long_context"]) if "long_context" in raw else None,
                    long_context_applied=bool(raw.get("long_context_applied", False)),
                    vendor=_optional_text(raw.get("vendor")),
                    source=_optional_text(raw.get("source")),
                    captured=_optional_text(raw.get("captured")),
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
    models = dict(doc.get("models") or {})
    if file.resolve() == PACKAGE_PRICING.resolve():
        # Bundled direct-vendor prices never override a Cursor row.
        with VENDOR_PRICING.open("rb") as handle:
            for name, raw in (tomllib.load(handle).get("models") or {}).items():
                models.setdefault(name, raw)
    return PriceCard(
        models=models,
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
    long_context_list_micro: int
    non_fast_long_context_list_micro: int
    long_context_status: str
    long_context_assumption: str | None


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
    single_request: bool = False,
) -> Priced:
    """Price known single requests directly and show a range for ambiguous aggregates."""
    rates = card.resolve(model)
    rule = rates.long_context
    status = "not_applicable"
    if rates.long_context_applied:
        status = "applied"
    elif rule:
        length = input_tokens + cache_write
        if rule.threshold_basis == "prompt":
            length += cache_read
        status = "no"
        if length > rule.threshold_tokens:
            status = "yes" if single_request else "unknown"

    tokens = dict(zip(TOKEN_TYPES, (input_tokens, cache_write, cache_read, output_tokens), strict=True))
    base = card.resolve(rates.non_fast) if rates.fast and rates.non_fast else rates
    max_multiplier = Decimal("1.2") if max_mode else Decimal(1)
    extra = Decimal(0)
    if team_token_rate and card.eligible_for_token_rate(model, rates.priced_as):
        extra = sum(tokens.values()) * card.token_rate_per_mtok / Decimal(1_000_000)

    def price(row: Rates, *, long_context: bool) -> int:
        return usd_to_micro(row.token_cost(tokens, long_context=long_context) * max_multiplier + extra)

    applied = status in {"yes", "applied"}
    listed = price(rates, long_context=applied)
    non_fast = price(base, long_context=applied) if base is not rates else listed
    upper, non_fast_upper = listed, non_fast
    if status == "unknown":
        upper = price(rates, long_context=True)
        non_fast_upper = price(base, long_context=True) if base is not rates else upper
    return Priced(
        list_micro=listed,
        non_fast_list_micro=non_fast,
        fast=rates.fast,
        priced_as=rates.priced_as,
        used_default=rates.priced_as == "default",
        note=rates.note,
        long_context_list_micro=upper,
        non_fast_long_context_list_micro=non_fast_upper,
        long_context_status=status,
        long_context_assumption=rule.assumption if rule else None,
    )


def _dec(value: object) -> Decimal:
    return Decimal(str(value))


def _optional_text(value: object) -> str | None:
    return str(value) if value else None


def _looks_fast(model: str) -> bool:
    name = model.lower()
    return "-fast" in name or name.endswith("fast")
