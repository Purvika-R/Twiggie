from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=4, max_length=128)
    name: str = "Twiggy User"
    city: str = "Bengaluru"
    address: str = "Central Bengaluru"
    lat: float | None = None
    lng: float | None = None
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, ge=50, le=50000)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    city: str | None = None
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=50, le=50000)


class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=50, le=50000)
    address: str | None = None
    name: str | None = None


class UserProfileResponse(BaseModel):
    id: int
    email: str
    name: str
    city: str
    address: str
    lat: float
    lng: float
    diet: str
    allergens: list[str]
    default_budget: int


class AuthResponse(BaseModel):
    token: str
    user: UserProfileResponse


class CartAddRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)


class CartUpdateRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class PreviewOrderResponse(BaseModel):
    confirmation_id: str
    expires_at: datetime
    items: list[dict]
    restaurant_id: str
    restaurant_name: str
    total_amount: int
    delivery_address: str
    eta_minutes: int
    requires_high_value_confirm: bool
    high_value_threshold_inr: int
    message: str


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_ack: bool = False


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: list[dict] = Field(default_factory=list)
