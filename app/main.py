"""Main FastAPI entrypoint serving Commerce API, MCP server (/mcp), and Genie Web UI (/)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from sqlalchemy import inspect, text

from app.api import auth_routes, chat_routes, commerce_routes
from app.db import Base, SessionLocal, engine
from app.mcp_server import build_mcp_asgi_app, mcp
from app.models import Restaurant
from app.seed import seed_database


STATIC_DIR = Path(__file__).resolve().parent / "static"


def _ensure_confirmation_specifications_column() -> None:
    """Add order_confirmations.specifications on existing databases if missing."""
    inspector = inspect(engine)
    if "order_confirmations" not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns("order_confirmations")}
    if "specifications" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE order_confirmations ADD COLUMN specifications TEXT NOT NULL DEFAULT ''"))


def _ensure_cart_item_snapshot_columns() -> None:
    """Add dish snapshot columns to cart_items on existing databases if missing."""
    inspector = inspect(engine)
    if "cart_items" not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns("cart_items")}
    with engine.begin() as conn:
        if "dish_name" not in cols:
            conn.execute(text("ALTER TABLE cart_items ADD COLUMN dish_name VARCHAR(160) NOT NULL DEFAULT ''"))
        if "unit_price" not in cols:
            conn.execute(text("ALTER TABLE cart_items ADD COLUMN unit_price INTEGER NOT NULL DEFAULT 0"))
        if "prep_minutes" not in cols:
            conn.execute(text("ALTER TABLE cart_items ADD COLUMN prep_minutes INTEGER NOT NULL DEFAULT 0"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure schema exists and dataset is seeded idempotently on startup
    Base.metadata.create_all(bind=engine)
    _ensure_confirmation_specifications_column()
    _ensure_cart_item_snapshot_columns()
    with SessionLocal() as db:
        if db.query(Restaurant).count() == 0:
            try:
                seed_database(db)
            except FileNotFoundError:
                pass
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie",
    version="1.0.0",
    description="AI-powered food ordering platform with Commerce API, remote MCP server, and Genie web chat.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes.router)
app.include_router(commerce_routes.router)
app.include_router(chat_routes.router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "twiggy-genie"}


@app.get("/")
def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/mcp", build_mcp_asgi_app())
