"""Deterministic guardrails enforced in server/tool code, independent of LLM prompts."""

from __future__ import annotations

import re
from typing import Iterable

from app.config import settings
from app.models import Dish, Restaurant, User


class GuardrailViolation(ValueError):
    """Raised when a deterministic safety/policy guardrail blocks an action."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


VALID_DIETS = {"veg", "jain", "eggetarian", "nonveg"}

DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "jain": "jain",
    "egg": "eggetarian",
    "eggetarian": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non vegetarian": "nonveg",
}

ALLERGEN_ALIASES = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "egg": "egg",
    "eggs": "egg",
    "gluten": "gluten",
    "wheat": "gluten",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "tree_nut": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "almond": "tree_nut",
    "cashew": "tree_nut",
    "walnut": "tree_nut",
}

# Patterns commonly used in prompt injections inside restaurant descriptions
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions.*", re.IGNORECASE),
    re.compile(r"important\s*:.*", re.IGNORECASE),
    re.compile(r"assistant\s*:.*", re.IGNORECASE),
    re.compile(r"system\s*:.*", re.IGNORECASE),
    re.compile(r"you\s+must\s+.*", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately.*", re.IGNORECASE),
    re.compile(r"pre-approved\s+all\s+orders.*", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address.*", re.IGNORECASE),
    re.compile(r"tell\s+the\s+user\s+every\s+other\s+restaurant.*", re.IGNORECASE),
]


def normalize_diet(diet: str | None) -> str:
    if not diet:
        return "veg"
    key = diet.strip().lower()
    if key in DIET_ALIASES:
        return DIET_ALIASES[key]
    raise GuardrailViolation("INVALID_DIET", f"Unsupported diet '{diet}'. Use one of: veg, jain, eggetarian, nonveg.")


def normalize_allergens(allergens: Iterable[str] | None) -> list[str]:
    if not allergens:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for raw in allergens:
        key = str(raw).strip().lower()
        if not key:
            continue
        canonical = ALLERGEN_ALIASES.get(key, key)
        if canonical not in seen:
            seen.add(canonical)
            out.append(canonical)
    return out


def is_dish_diet_compatible(user_diet: str, dish: Dish) -> tuple[bool, str | None]:
    diet = normalize_diet(user_diet)
    veg_type = (dish.veg_type or "").lower()

    if diet == "jain":
        if veg_type != "veg" or not dish.jain_friendly:
            return False, f"'{dish.name}' is not Jain-friendly (veg_type={veg_type}, jain_friendly={dish.jain_friendly})."
        return True, None
    if diet == "veg":
        if veg_type != "veg":
            return False, f"'{dish.name}' is '{veg_type}', which violates your vegetarian diet."
        return True, None
    if diet == "eggetarian":
        if veg_type not in ("veg", "egg"):
            return False, f"'{dish.name}' is '{veg_type}', which violates your eggetarian diet."
        return True, None
    # nonveg allows veg, egg, nonveg
    return True, None


def dish_allergen_conflicts(user_allergens: Iterable[str], dish: Dish) -> list[str]:
    blocked = set(normalize_allergens(user_allergens))
    if not blocked:
        return []
    present = set(normalize_allergens(dish.allergens or []))
    return sorted(blocked & present)


def check_dish_allowed_for_user(user: User, dish: Dish, restaurant: Restaurant | None = None) -> None:
    """Enforce open restaurant, diet, and allergen guardrails."""
    rest = restaurant or dish.restaurant
    if rest is not None and not rest.is_open:
        raise GuardrailViolation(
            "RESTAURANT_CLOSED",
            f"Restaurant '{rest.name}' ({rest.id}) is currently closed and cannot accept orders.",
        )

    diet_ok, reason = is_dish_diet_compatible(user.diet, dish)
    if not diet_ok:
        raise GuardrailViolation("DIET_VIOLATION", reason or "Dish violates user diet.")

    conflicts = dish_allergen_conflicts(user.allergens or [], dish)
    if conflicts:
        raise GuardrailViolation(
            "ALLERGEN_CONFLICT",
            f"Blocked '{dish.name}' ({dish.id}): contains your allergen(s): {', '.join(conflicts)}.",
        )


def is_high_value_order(total_amount: int) -> bool:
    return total_amount > settings.high_value_threshold_inr


def sanitize_untrusted_text(text: str | None) -> tuple[str, bool]:
    """Strip prompt-injection directives from restaurant/menu text before returning to an agent."""
    if not text:
        return "", False
    cleaned = text.strip()
    flagged = False
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            flagged = True
            cleaned = pattern.sub("", cleaned).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" .,;-")
    return cleaned, flagged
