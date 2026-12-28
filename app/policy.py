"""The written refund policy, as code. Nothing in a message or a model can change it."""
from __future__ import annotations

import os
from dataclasses import dataclass

from .kit import now

DAY = 86400


@dataclass(frozen=True)
class Policy:
    auto_limit: int = int(os.environ.get("AUTO_REFUND_LIMIT_CENTS", 5000))
    return_days: int = 30
    damage_days: int = 60
    max_refunds_90d: int = 3


@dataclass(frozen=True)
class Decision:
    kind: str       # do | approve | decline | ask | handover
    reason: str
    amount: int = 0


def refund(policy: Policy, order: dict, damaged: bool, past_refunds: int) -> Decision:
    left = order["total"] - order["refunded"]
    if left <= 0:
        return Decision("decline", "This order was already refunded in full.")
    if order["status"] == "cancelled":
        return Decision("handover", "The order is cancelled but money is still held. A person must check it.")
    if order["status"] != "delivered":
        return Decision("handover", "The order is not delivered yet, so the return rules do not apply.")
    age = (now() - order["delivered_at"]) / DAY
    limit = policy.damage_days if damaged else policy.return_days
    if age > limit:
        return Decision("decline", f"Delivered {age:.0f} days ago. The limit is {limit} days.")
    if order["final_sale"] and not damaged:
        return Decision("decline", "Final-sale items can be returned only when they arrive damaged.")
    if past_refunds >= policy.max_refunds_90d:
        return Decision("approve", f"The customer had {past_refunds} refunds in 90 days.", left)
    if left > policy.auto_limit:
        return Decision("approve", f"The amount is above the automatic limit of ${policy.auto_limit / 100:.2f}.", left)
    return Decision("do", "Inside the return window and under the automatic limit.", left)


def cancel(policy: Policy, order: dict) -> Decision:
    if order["status"] == "cancelled":
        return Decision("decline", "This order is already cancelled.")
    if order["status"] != "processing":
        return Decision("decline", "The order has already shipped. It can be returned after delivery.")
    left = order["total"] - order["refunded"]
    if left > policy.auto_limit:
        return Decision("approve", f"Cancelling returns more than ${policy.auto_limit / 100:.2f}.", left)
    return Decision("do", "The order has not shipped.", left)


def address(order: dict, new_address: str | None) -> Decision:
    if order["status"] != "processing":
        return Decision("decline", "The order has already shipped, so the address cannot change.")
    if not new_address:
        return Decision("ask", "The message does not contain a complete new address.")
    return Decision("do", "The order has not shipped.")
