"""The developer's own electricity price, the only price the Financial Impact calculation accepts (Ticket 27)."""

from __future__ import annotations

OWN_PRICE_ONLY = "Enter your own electricity price."


def user_price(value) -> dict:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return {"basis": "user_entered", "status": "unavailable", "reason": "Enter an illustrative price ($/MWh)."}
    if not (-1000 <= v <= 1000):
        return {"basis": "user_entered", "status": "unavailable", "reason": "Illustrative price must be between -1,000 and 1,000 $/MWh."}
    return {"basis": "user_entered", "status": "available", "value": v,
            "label": "user-entered illustrative price (hypothetical); not PJM data"}
