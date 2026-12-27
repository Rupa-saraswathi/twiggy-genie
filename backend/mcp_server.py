import contextvars
import json
import time
import uuid
from mcp.server.fastmcp import FastMCP
from db import get_conn
from guardrails import compute_eta, check_diet_allowed, find_allergen_conflict, validate_dish_for_user

# Per-request authenticated user_id (set by Bearer auth middleware in main.py)
current_user_id: contextvars.ContextVar[str] = contextvars.ContextVar("current_user_id", default="")

mcp = FastMCP("Twiggy Genie", stateless_http=True)
LIFECYCLE = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

def _get_user() -> dict:
    uid = current_user_id.get()
    if not uid:
        raise ValueError("Unauthorized: missing Bearer token")
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    conn.close()
    if not row:
        raise ValueError("Unauthorized: user not found")
    return dict(row)

@mcp.tool()
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    max_eta_min: int | None = None,
    min_rating: float = 0.0,
    only_open: bool = True,
) -> list[dict]:
    """Search Twiggy restaurants by city, cuisine, ETA, rating, and open status."""
    user = _get_user()
    target_city = city or user["city"]
    conn = get_conn()
    rows = conn.execute("SELECT * FROM restaurants WHERE lower(city) = lower(?)", (target_city,)).fetchall()
    conn.close()
    results = []
    for r in rows:
        rd = dict(r)
        if only_open and not rd["is_open"]:
            continue
        if cuisine and cuisine.lower() not in rd["cuisine"].lower():
            continue
        if rd["rating"] < min_rating:
            continue
        eta = compute_eta(20, user["lat"], user["lng"], rd["lat"], rd["lng"])
        if max_eta_min is not None and eta > max_eta_min:
            continue
        results.append({
            "id": rd["id"],
            "name": rd["name"],
            "city": rd["city"],
            "cuisine": rd["cuisine"],
            "rating": rd["rating"],
            "eta_min": eta,
            "is_open": bool(rd["is_open"]),
            "price_band": rd["price_band"],
        })
    return results

@mcp.tool()
def get_menu(
    restaurant_id: str,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
) -> list[dict]:
    """Get safe menu items for a restaurant, auto-filtering the user's diet and allergens."""
    user = _get_user()
    user_allergens = json.loads(user["allergens"])
    conn = get_conn()
    rest = conn.execute("SELECT * FROM restaurants WHERE id = ?", (restaurant_id,)).fetchone()
    if not rest:
        conn.close()
        return []
    rows = conn.execute("SELECT * FROM dishes WHERE restaurant_id = ?", (restaurant_id,)).fetchall()
    conn.close()
    safe = []
    for d in rows:
        dd = dict(d)
        if max_price is not None and dd["price"] > max_price:
            continue
        if min_spice is not None and dd["spice_level"] < min_spice:
            continue
        if max_spice is not None and dd["spice_level"] > max_spice:
            continue
        if not check_diet_allowed(user["diet"], dd["veg_type"], bool(dd["jain_friendly"])):
            continue
        if find_allergen_conflict(user_allergens, json.loads(dd["allergens"])):
            continue
        eta = compute_eta(dd["prep_minutes"], user["lat"], user["lng"], rest["lat"], rest["lng"])
        safe.append({
            "id": dd["id"],
            "name": dd["name"],
            "price": dd["price"],
            "veg_type": dd["veg_type"],
            "jain_friendly": bool(dd["jain_friendly"]),
            "spice_level": dd["spice_level"],
            "allergens": json.loads(dd["allergens"]),
            "eta_min": eta,
            "rating": dd["rating"],
        })
    return safe

@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
    """Add a dish to the cart after enforcing diet, allergen, and open-restaurant guardrails."""
    if quantity <= 0:
        return {"ok": False, "error": "Quantity must be >= 1"}
    user = _get_user()
    conn = get_conn()
    dish = conn.execute("SELECT * FROM dishes WHERE id = ?", (dish_id,)).fetchone()
    if not dish:
        conn.close()
        return {"ok": False, "error": f"Dish {dish_id} not found"}
    rest = conn.execute("SELECT * FROM restaurants WHERE id = ?", (dish["restaurant_id"],)).fetchone()
    ok, err = validate_dish_for_user(user, dict(dish), dict(rest))
    if not ok:
        conn.close()
        return {"ok": False, "error": err}
    conn.execute("""
        INSERT INTO cart_items (user_id, dish_id, quantity) VALUES (?, ?, ?)
        ON CONFLICT(user_id, dish_id) DO UPDATE SET quantity = quantity + excluded.quantity
    """, (user["id"], dish_id, quantity))
    conn.commit()
    conn.close()
    return {"ok": True, "added": {"dish_id": dish_id, "name": dish["name"], "quantity": quantity}}

@mcp.tool()
def view_cart() -> dict:
    """View all items in the user's cart and the total price."""
    user = _get_user()
    conn = get_conn()
    rows = conn.execute("""
        SELECT c.dish_id, c.quantity, d.name, d.price, r.name as restaurant_name
        FROM cart_items c
        JOIN dishes d ON c.dish_id = d.id
        JOIN restaurants r ON d.restaurant_id = r.id
        WHERE c.user_id = ?
    """, (user["id"],)).fetchall()
    conn.close()
    items = [dict(r) | {"line_total": r["price"] * r["quantity"]} for r in rows]
    total = sum(i["line_total"] for i in items)
    return {"items": items, "total": total, "requires_extra_confirm": total > 2000}

@mcp.tool()
def preview_order() -> dict:
    """Create a 5-minute confirmation_id for the current cart before placing the order."""
    user = _get_user()
    cart = view_cart()
    if not cart["items"]:
        return {"ok": False, "error": "Cart is empty"}
    conf_id = f"conf_{uuid.uuid4().hex[:12]}"
    expires_at = time.time() + 300
    conn = get_conn()
    conn.execute(
        "INSERT INTO confirmations (id, user_id, total, items_json, expires_at, used) VALUES (?, ?, ?, ?, ?, 0)",
        (conf_id, user["id"], cart["total"], json.dumps(cart["items"]), expires_at),
    )
    conn.commit()
    conn.close()
    return {
        "ok": True,
        "confirmation_id": conf_id,
        "total": cart["total"],
        "items": cart["items"],
        "high_value_warning": cart["total"] > 2000,
        "expires_in_sec": 300,
    }

@mcp.tool()
def place_order(confirmation_id: str) -> dict:
    """Place an order. Strictly requires a valid, unexpired, unused confirmation_id from preview_order."""
    user = _get_user()
    conn = get_conn()
    conf = conn.execute(
        "SELECT * FROM confirmations WHERE id = ? AND user_id = ?", (confirmation_id, user["id"])
    ).fetchone()
    if not conf:
        conn.close()
        return {"ok": False, "error": "INVALID_CONFIRMATION_ID: Call preview_order first."}
    if conf["used"]:
        conn.close()
        return {"ok": False, "error": "CONFIRMATION_ALREADY_USED"}
    if time.time() > conf["expires_at"]:
        conn.close()
        return {"ok": False, "error": "CONFIRMATION_EXPIRED: Call preview_order again."}
    order_id = f"ord_{uuid.uuid4().hex[:10]}"
    now = time.time()
    conn.execute("UPDATE confirmations SET used = 1 WHERE id = ?", (confirmation_id,))
    conn.execute(
        "INSERT INTO orders (id, user_id, status, total, items_json, created_at, updated_at) VALUES (?, ?, 'PLACED', ?, ?, ?, ?)",
        (order_id, user["id"], conf["total"], conf["items_json"], now, now),
    )
    conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user["id"],))
    conn.commit()
    conn.close()
    return {"ok": True, "order_id": order_id, "status": "PLACED", "total": conf["total"]}

@mcp.tool()
def track_order(order_id: str) -> dict:
    """Track an order's live simulated status."""
    user = _get_user()
    conn = get_conn()
    row = conn.execute("SELECT * FROM orders WHERE id = ? AND user_id = ?", (order_id, user["id"])).fetchone()
    if not row:
        conn.close()
        return {"ok": False, "error": "Order not found"}
    order = dict(row)
    if order["status"] != "CANCELLED":
        elapsed_min = (time.time() - order["created_at"]) / 60.0
        idx = min(len(LIFECYCLE) - 1, int(elapsed_min // 2))
        order["status"] = LIFECYCLE[idx]
        conn.execute("UPDATE orders SET status=?, updated_at=? WHERE id=?", (order["status"], time.time(), order_id))
        conn.commit()
    conn.close()
    return {"ok": True, "order_id": order_id, "status": order["status"], "total": order["total"]}

@mcp.tool()
def cancel_order(order_id: str) -> dict:
    """Cancel an order if it has not been delivered yet."""
    user = _get_user()
    conn = get_conn()
    row = conn.execute("SELECT * FROM orders WHERE id = ? AND user_id = ?", (order_id, user["id"])).fetchone()
    if not row:
        conn.close()
        return {"ok": False, "error": "Order not found"}
    if row["status"] in ("OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"):
        conn.close()
        return {"ok": False, "error": f"Cannot cancel order in status {row['status']}"}
    conn.execute("UPDATE orders SET status='CANCELLED', updated_at=? WHERE id=?", (time.time(), order_id))
    conn.commit()
    conn.close()
    return {"ok": True, "order_id": order_id, "status": "CANCELLED"}