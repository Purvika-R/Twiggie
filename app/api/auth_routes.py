import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import (
    city_default_coords,
    get_current_user,
    hash_password,
    issue_token,
    verify_password,
)
from app.db import get_db
from app.guardrails import GuardrailViolation, normalize_allergens, normalize_diet
from app.models import User
from app.schemas import (
    AuthResponse,
    EvalTokenRequest,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserProfileResponse,
)

router = APIRouter(prefix="/api", tags=["auth"])


def _to_profile(user: User) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        city=user.city,
        address=user.address,
        lat=user.lat,
        lng=user.lng,
        diet=user.diet,
        allergens=list(user.allergens or []),
        default_budget=user.default_budget,
    )


@router.post("/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="Email is already registered.")
    try:
        diet = normalize_diet(payload.diet)
    except GuardrailViolation as exc:
        raise HTTPException(status_code=400, detail=exc.message)

    lat, lng = (payload.lat, payload.lng) if (payload.lat is not None and payload.lng is not None) else city_default_coords(payload.city)
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        name=payload.name.strip() or "Twiggy User",
        city=payload.city.strip(),
        address=payload.address.strip() or f"Central {payload.city.strip()}",
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=normalize_allergens(payload.allergens),
        default_budget=payload.default_budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = issue_token(db, user, label="signup")
    return AuthResponse(token=token, user=_to_profile(user))


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = issue_token(db, user, label="login")
    return AuthResponse(token=token, user=_to_profile(user))


@router.get("/profile", response_model=UserProfileResponse)
def get_profile(user: User = Depends(get_current_user)):
    return _to_profile(user)


@router.patch("/profile", response_model=UserProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.name is not None:
        user.name = payload.name.strip() or user.name
    if payload.city is not None:
        user.city = payload.city.strip()
        if payload.lat is None or payload.lng is None:
            user.lat, user.lng = city_default_coords(user.city)
    if payload.address is not None:
        user.address = payload.address.strip()
    if payload.lat is not None and payload.lng is not None:
        user.lat, user.lng = payload.lat, payload.lng
    if payload.diet is not None:
        try:
            user.diet = normalize_diet(payload.diet)
        except GuardrailViolation as exc:
            raise HTTPException(status_code=400, detail=exc.message)
    if payload.allergens is not None:
        user.allergens = normalize_allergens(payload.allergens)
    if payload.default_budget is not None:
        user.default_budget = payload.default_budget

    db.commit()
    db.refresh(user)
    return _to_profile(user)


@router.post("/eval/token")
def create_eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    """Create a fresh user with the given profile and return a bearer token valid for REST + MCP."""
    try:
        diet = normalize_diet(payload.diet)
    except GuardrailViolation as exc:
        raise HTTPException(status_code=400, detail=exc.message)

    city = payload.city.strip() or "Bengaluru"
    lat, lng = city_default_coords(city)
    slug = secrets.token_hex(6)
    user = User(
        email=f"eval_{slug}@twiggy.local",
        password_hash=hash_password(secrets.token_urlsafe(16)),
        name=payload.name or f"Eval User ({diet}, {city})",
        city=city,
        address=payload.address or f"Central {city}",
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=normalize_allergens(payload.allergens),
        default_budget=payload.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = issue_token(db, user, label="eval")
    return {
        "token": token,
        "user": _to_profile(user).model_dump(),
    }
