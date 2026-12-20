"""Formattazione decimale per costi/stringhe decimali del contratto (contratto §1)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

_QUANT = Decimal("0.000001")


def to_decimal(value: object) -> Decimal:
    """Converte un valore in `Decimal` (stringa/numero/None → 0)."""

    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def decimal_str(value: object) -> str:
    """Stringa decimale stabile senza notazione scientifica (`"0"`, `"1.08"`)."""

    quantized = to_decimal(value).quantize(_QUANT)
    text = format(quantized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


__all__ = ["decimal_str", "to_decimal"]
