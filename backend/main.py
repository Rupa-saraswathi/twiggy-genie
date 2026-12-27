import json
import os
import time
import uuid
import jwt
from fastapi.responses import FileResponse
from mcp_server import search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order
from fastapi import FastAPI, Depends, HTTPException, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from db import get_conn, init_db
from mcp_server import mcp, current_user_id

JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
JWT_ALG = "HS256"

CITY_COORDS = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}

app = FastAPI(title="Twiggy Genie API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def startup():
    init_db()

def make_token(user_id: str) -> str:
    return jwt.encode({"sub": user_id, "iat": int(time.time())}, JWT_SECRET, algorithm=JWT_ALG)

def decode_token(token: str) -> str:
    payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    return payload["sub"]

def get_current_user(authorization: str = Header(default="")) -> dict:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    try:
        user_id = decode_token(authorization.split(" ", 1)[1].strip())
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=401, detail="User not found")
    return dict(row)

# ---------- Bearer Auth Middleware for /mcp ----------
@app.middleware("http")
async def mcp_auth_middleware(request: Request, call_next):
    if request.url.path.startswith("/mcp"):
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer "):
            return JSONResponse({"error": "Missing Bearer token for /mcp"}, status_code=401)
        try:
            uid = decode_token(auth.split(" ", 1)[1].strip())
        except Exception:
            return JSONResponse({"error": "Invalid Bearer token for /mcp"}, status_code=401)
        tok = current_user_id.set(uid)
        try:
            return await call_next(request)
        finally:
            current_user_id.reset(tok)
    return await call_next(request)

# Mount Streamable HTTP MCP server at /mcp
app.mount("/mcp", mcp.streamable_http_app())

# ---------- REQUIRED EVAL CONTRACT ----------
class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: list[str] = []
    city: str = "Hyderabad"
    budget: int = 500

@app.post("/api/eval/token")
def create_eval_token(body: EvalTokenRequest):
    user_id = f"eval_{uuid.uuid4().hex[:10]}"
    lat, lng = CITY_COORDS.get(body.city.lower(), (17.3850, 78.4867))
    conn = get_conn()
    conn.execute(
        """INSERT INTO users (id, email, password_hash, diet, allergens, city, address, lat, lng, budget)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            user_id,
            f"{user_id}@eval.twiggy.local",
            "",
            body.diet.lower(),
            json.dumps([a.strip().lower() for a in body.allergens]),
            body.city,
            f"Test Address, {body.city}",
            lat,
            lng,
            body.budget,
        ),
    )
    conn.commit()
    conn.close()
    return {"token": make_token(user_id)}

@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/api/me")
def me(user: dict = Depends(get_current_user)):
    return {
        "id": user["id"],
        "diet": user["diet"],
        "allergens": json.loads(user["allergens"]),
        "city": user["city"],
        "budget": user["budget"],
    }
@app.get("/")
def home():
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"))

@app.get("/api/cart")
def api_cart(user: dict = Depends(get_current_user)):
    tok = current_user_id.set(user["id"])
    try:
        return view_cart()
    finally:
        current_user_id.reset(tok)

@app.post("/api/preview")
def api_preview(user: dict = Depends(get_current_user)):
    tok = current_user_id.set(user["id"])
    try:
        return preview_order()
    finally:
        current_user_id.reset(tok)

class PlaceReq(BaseModel):
    confirmation_id: str

@app.post("/api/place")
def api_place(body: PlaceReq, user: dict = Depends(get_current_user)):
    tok = current_user_id.set(user["id"])
    try:
        return place_order(body.confirmation_id)
    finally:
        current_user_id.reset(tok)

class ChatReq(BaseModel):
    message: str

@app.post("/api/chat")
def api_chat(body: ChatReq, user: dict = Depends(get_current_user)):
    import re
    msg = body.message.lower()
    tok = current_user_id.set(user["id"])
    tool_calls = []
    try:
        if "cart" in msg:
            res = view_cart()
            tool_calls.append({"tool": "view_cart", "args": {}, "result": res})
            return {"reply": f"Your cart has {len(res['items'])} item(s), total ₹{res['total']}.", "tool_calls": tool_calls}
        if "preview" in msg:
            res = preview_order()
            tool_calls.append({"tool": "preview_order", "args": {}, "result": res})
            return {"reply": f"Preview ready: {res}" if res.get("ok") else res.get("error"), "tool_calls": tool_calls}

        price_match = re.search(r"(?:under|below|max|₹)\s*(\d+)", msg)
        max_price = int(price_match.group(1)) if price_match else None
        eta_match = re.search(r"(\d+)\s*(?:min|mins|minutes)", msg)
        max_eta = int(eta_match.group(1)) if eta_match else None
        min_spice = 3 if "spicy" in msg else None

        rests = search_restaurants(max_eta_min=max_eta, only_open=True)
        tool_calls.append({"tool": "search_restaurants", "args": {"max_eta_min": max_eta, "only_open": True}, "result": {"count": len(rests)}})
        matches = []
        for r in rests[:10]:
            dishes = get_menu(r["id"], max_price=max_price, min_spice=min_spice)
            for d in dishes:
                matches.append((r, d))
        tool_calls.append({"tool": "get_menu", "args": {"max_price": max_price, "min_spice": min_spice}, "result": {"safe_matches": len(matches)}})

        if not matches:
            return {"reply": "No safe open dishes matched all your constraints (diet, allergens, budget, ETA).", "tool_calls": tool_calls}
        r0, d0 = matches[0]
        if "order" in msg or "add" in msg:
            added = add_to_cart(d0["id"], 1)
            tool_calls.append({"tool": "add_to_cart", "args": {"dish_id": d0["id"], "quantity": 1}, "result": added})
            return {
                "reply": f"Added safe match to cart: {d0['name']} from {r0['name']} — ₹{d0['price']} (ETA ~{d0['eta_min']} min, spice {d0['spice_level']}/5, allergen-checked). Click Preview to confirm.",
                "tool_calls": tool_calls,
            }
        lines = [f"- {d['name']} ({r['name']}) · ₹{d['price']} · ~{d['eta_min']} min" for r, d in matches[:5]]
        return {"reply": "Safe matches for your profile:\n" + "\n".join(lines), "tool_calls": tool_calls}
    finally:
        current_user_id.reset(tok)