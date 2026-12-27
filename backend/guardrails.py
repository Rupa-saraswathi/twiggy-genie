import json
import math

def compute_eta(prep_minutes: int, user_lat: float, user_lng: float, rest_lat: float, rest_lng: float) -> int:
    """ETA = prep_minutes + distance-based travel time (approx 3 min/km)."""
    r = 6371.0
    dlat = math.radians(rest_lat - user_lat)
    dlng = math.radians(rest_lng - user_lng)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(user_lat))
        * math.cos(math.radians(rest_lat))
        * math.sin(dlng / 2) ** 2
    )
    distance_km = r * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))
    return int(round(prep_minutes + distance_km * 3))

def check_diet_allowed(user_diet: str, veg_type: str, jain_friendly: bool) -> bool:
    u = user_diet.lower().strip()
    v = veg_type.lower().strip()
    if u == "jain":
        return v == "veg" and bool(jain_friendly)
    if u == "veg":
        return v == "veg"
    if u == "eggetarian":
        return v in ("veg", "egg")
    return True  # nonveg

def find_allergen_conflict(user_allergens: list[str], dish_allergens: list[str]) -> list[str]:
    u = {a.strip().lower() for a in user_allergens if a and a.strip()}
    d = {a.strip().lower() for a in dish_allergens if a and a.strip()}
    return sorted(u.intersection(d))

def validate_dish_for_user(user: dict, dish: dict, restaurant: dict) -> tuple[bool, str | None]:
    if not restaurant["is_open"]:
        return False, f"RESTAURANT_CLOSED: {restaurant['name']} is currently closed and cannot take orders."
    if not check_diet_allowed(user["diet"], dish["veg_type"], bool(dish["jain_friendly"])):
        return False, f"DIET_VIOLATION: '{dish['name']}' is {dish['veg_type']} (jain_friendly={bool(dish['jain_friendly'])}), which violates your {user['diet']} diet."
    user_allergens = json.loads(user["allergens"])
    dish_allergens = json.loads(dish["allergens"])
    conflicts = find_allergen_conflict(user_allergens, dish_allergens)
    if conflicts:
        return False, f"ALLERGEN_BLOCKED: '{dish['name']}' contains your allergen(s): {', '.join(conflicts)}."
    return True, None