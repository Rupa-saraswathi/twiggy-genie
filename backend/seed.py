import json
import os
from db import get_conn, init_db

DATA_DIR = os.path.join(os.path.dirname(__file__), "data", "twiggy_genie_v1")

def seed():
    init_db()
    conn = get_conn()
    cur = conn.cursor()

    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f)

    with open(os.path.join(DATA_DIR, "dishes.json"), "r", encoding="utf-8") as f:
        dishes = json.load(f)

    for r in restaurants:
        cur.execute("""
            INSERT OR REPLACE INTO restaurants
            (id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            r["id"],
            r["name"],
            r["city"],
            r["cuisine"],
            r.get("description", ""),
            r["lat"],
            r["lng"],
            r.get("rating", 4.0),
            r.get("open_hours", ""),
            1 if r.get("is_open", True) else 0,
            r.get("price_band", 2),
        ))

    for d in dishes:
        allergens = [a.strip().lower() for a in d.get("allergens", []) if a and a.strip()]
        cur.execute("""
            INSERT OR REPLACE INTO dishes
            (id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, price, prep_minutes, rating)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            d["id"],
            d["restaurant_id"],
            d["name"],
            d["veg_type"].lower(),
            1 if d.get("jain_friendly", False) else 0,
            int(d.get("spice_level", 2)),
            json.dumps(allergens),
            int(d["price"]),
            int(d["prep_minutes"]),
            d.get("rating", 4.0),
        ))

    conn.commit()
    r_count = cur.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
    d_count = cur.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
    conn.close()
    print(f"Seeded {r_count} restaurants and {d_count} dishes.")

if __name__ == "__main__":
    seed()