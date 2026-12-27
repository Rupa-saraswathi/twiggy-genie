import os
import sqlite3

DB_PATH = os.getenv("DATABASE_PATH", os.path.join(os.path.dirname(__file__), "twiggy.db"))

def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        email TEXT UNIQUE,
        password_hash TEXT,
        diet TEXT NOT NULL DEFAULT 'nonveg',   -- veg | jain | eggetarian | nonveg
        allergens TEXT NOT NULL DEFAULT '[]',  -- JSON list of lowercase strings
        city TEXT NOT NULL DEFAULT 'Hyderabad',
        address TEXT NOT NULL DEFAULT 'Default Address',
        lat REAL NOT NULL DEFAULT 17.3850,
        lng REAL NOT NULL DEFAULT 78.4867,
        budget INTEGER NOT NULL DEFAULT 500
    );

    CREATE TABLE IF NOT EXISTS restaurants (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        city TEXT NOT NULL,
        cuisine TEXT NOT NULL,
        description TEXT DEFAULT '',
        lat REAL NOT NULL,
        lng REAL NOT NULL,
        rating REAL DEFAULT 4.0,
        open_hours TEXT DEFAULT '',
        is_open INTEGER DEFAULT 1,
        price_band INTEGER DEFAULT 2
    );

    CREATE TABLE IF NOT EXISTS dishes (
        id TEXT PRIMARY KEY,
        restaurant_id TEXT NOT NULL,
        name TEXT NOT NULL,
        veg_type TEXT NOT NULL,                -- veg | egg | nonveg
        jain_friendly INTEGER NOT NULL DEFAULT 0,
        spice_level INTEGER NOT NULL DEFAULT 2, -- 1 to 5
        allergens TEXT NOT NULL DEFAULT '[]',  -- JSON list
        price INTEGER NOT NULL,
        prep_minutes INTEGER NOT NULL,
        rating REAL DEFAULT 4.0,
        FOREIGN KEY (restaurant_id) REFERENCES restaurants(id)
    );

    CREATE TABLE IF NOT EXISTS cart_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        dish_id TEXT NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 1,
        UNIQUE(user_id, dish_id)
    );

    CREATE TABLE IF NOT EXISTS confirmations (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        total INTEGER NOT NULL,
        items_json TEXT NOT NULL,
        expires_at REAL NOT NULL,
        used INTEGER DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS orders (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        status TEXT NOT NULL,                  -- PLACED | ACCEPTED | PREPARING | OUT_FOR_DELIVERY | DELIVERED | CANCELLED
        total INTEGER NOT NULL,
        items_json TEXT NOT NULL,
        created_at REAL NOT NULL,
        updated_at REAL NOT NULL
    );
    """)
    conn.commit()
    conn.close()