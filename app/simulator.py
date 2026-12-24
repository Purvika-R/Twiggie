"""Order lifecycle simulator: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Order


ORDER_STATES = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]

NEXT_STATE = {ORDER_STATES[i]: ORDER_STATES[i + 1] for i in range(len(ORDER_STATES) - 1)}
CANCELLABLE_STATES = {"PLACED", "ACCEPTED"}


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def maybe_auto_advance(db: Session, order: Order) -> Order:
    """If AUTO_ADVANCE_SECONDS > 0, progress order status based on elapsed time."""
    step_seconds = settings.auto_advance_seconds
    if step_seconds <= 0 or order.status in ("DELIVERED", "CANCELLED"):
        return order

    now = datetime.now(timezone.utc)
    elapsed = (now - _as_utc(order.status_updated_at)).total_seconds()
    steps = int(elapsed // step_seconds)
    if steps <= 0:
        return order

    idx = ORDER_STATES.index(order.status) if order.status in ORDER_STATES else 0
    new_idx = min(idx + steps, len(ORDER_STATES) - 1)
    if new_idx != idx:
        order.status = ORDER_STATES[new_idx]
        order.status_updated_at = now
        order.updated_at = now
        db.commit()
        db.refresh(order)
    return order


def advance_order_status(db: Session, order: Order) -> Order:
    """Manually advance an order one step forward in its lifecycle."""
    if order.status == "CANCELLED":
        raise ValueError("Cannot advance a cancelled order.")
    if order.status == "DELIVERED":
        return order
    nxt = NEXT_STATE.get(order.status)
    if not nxt:
        return order
    now = datetime.now(timezone.utc)
    order.status = nxt
    order.status_updated_at = now
    order.updated_at = now
    db.commit()
    db.refresh(order)
    return order
