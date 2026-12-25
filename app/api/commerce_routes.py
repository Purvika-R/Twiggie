import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.commerce import (
    add_to_cart,
    cancel_order,
    clear_cart,
    get_cart,
    get_menu,
    get_preference_summary,
    get_user_order,
    list_orders,
    place_order,
    preview_order,
    remove_from_cart,
    search_restaurants_and_dishes,
    serialize_order,
    track_order,
    update_cart_item,
)
from app.db import SessionLocal, get_db
from app.guardrails import GuardrailViolation
from app.models import User
from app.schemas import CartAddRequest, CartUpdateRequest, PlaceOrderRequest, PreviewOrderRequest
from app.simulator import advance_order_status

router = APIRouter(prefix="/api", tags=["commerce"])


def _handle_error(exc: Exception) -> HTTPException:
    if isinstance(exc, GuardrailViolation):
        return HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message})
    if isinstance(exc, ValueError):
        msg = str(exc)
        code = 404 if "not found" in msg.lower() else 400
        return HTTPException(status_code=code, detail={"code": "ERROR", "message": msg})
    return HTTPException(status_code=500, detail={"code": "INTERNAL", "message": str(exc)})


@router.get("/restaurants")
def search_restaurants(
    q: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    veg_only: bool | None = None,
    jain_only: bool | None = None,
    max_price: int | None = Query(default=None, ge=1),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    min_spice: int | None = Query(default=None, ge=1, le=5),
    max_spice: int | None = Query(default=None, ge=1, le=5),
    max_eta_minutes: int | None = Query(default=None, ge=1),
    include_closed: bool = False,
    respect_user_safety: bool = True,
    limit: int = Query(default=15, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return search_restaurants_and_dishes(
        db,
        user,
        query=q,
        city=city,
        cuisine=cuisine,
        veg_only=veg_only,
        jain_only=jain_only,
        max_price=max_price,
        min_rating=min_rating,
        min_spice=min_spice,
        max_spice=max_spice,
        max_eta_minutes=max_eta_minutes,
        include_closed=include_closed,
        respect_user_safety=respect_user_safety,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    include_unsafe: bool = True,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_menu(db, user, restaurant_id, include_unsafe=include_unsafe)
    except Exception as exc:
        raise _handle_error(exc)


@router.get("/cart")
def read_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_cart(db, user)


@router.post("/cart/items")
def add_cart_item(
    payload: CartAddRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return add_to_cart(db, user, payload.dish_id, payload.quantity)
    except Exception as exc:
        raise _handle_error(exc)


@router.patch("/cart/items/{dish_id}")
def patch_cart_item(
    dish_id: str,
    payload: CartUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return update_cart_item(db, user, dish_id, payload.quantity)
    except Exception as exc:
        raise _handle_error(exc)


@router.delete("/cart/items/{dish_id}")
def delete_cart_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return remove_from_cart(db, user, dish_id)
    except Exception as exc:
        raise _handle_error(exc)


@router.delete("/cart")
def wipe_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return clear_cart(db, user)


@router.post("/orders/preview")
def preview_user_order(
    payload: PreviewOrderRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        specs = payload.specifications if payload is not None else None
        return preview_order(db, user, specifications=specs)
    except Exception as exc:
        raise _handle_error(exc)


@router.post("/orders")
def submit_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return place_order(
            db,
            user,
            payload.confirmation_id,
            high_value_ack=payload.high_value_ack,
            specifications=payload.specifications,
        )
    except Exception as exc:
        raise _handle_error(exc)


@router.get("/orders")
def get_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"orders": list_orders(db, user)}


@router.get("/orders/{order_id}")
def get_order_detail(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return track_order(db, user, order_id)
    except Exception as exc:
        raise _handle_error(exc)


@router.post("/orders/{order_id}/advance")
def advance_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        order = get_user_order(db, user, order_id)
        updated = advance_order_status(db, order)
        return serialize_order(updated)
    except Exception as exc:
        raise _handle_error(exc)


@router.post("/orders/{order_id}/cancel")
def cancel_user_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return cancel_order(db, user, order_id)
    except Exception as exc:
        raise _handle_error(exc)


@router.get("/preferences")
def user_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_preference_summary(db, user)


@router.get("/orders/{order_id}/stream")
async def stream_order_status(order_id: str, user: User = Depends(get_current_user)):
    """Nice-to-have G3: push live order status updates via SSE."""
    async def event_gen():
        last_status = None
        for _ in range(120):
            with SessionLocal() as db:
                try:
                    data = track_order(db, user, order_id)
                except ValueError:
                    yield f"event: error\ndata: {json.dumps({'error': 'Order not found'})}\n\n"
                    return
            if data["status"] != last_status:
                last_status = data["status"]
                yield f"data: {json.dumps(data)}\n\n"
            if data["status"] in ("DELIVERED", "CANCELLED"):
                return
            await asyncio.sleep(2.0)

    return StreamingResponse(event_gen(), media_type="text/event-stream")
