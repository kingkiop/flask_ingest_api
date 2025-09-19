from flask import Flask, request, jsonify
import sqlite3, json
from datetime import datetime
from urllib.parse import urlparse

DB_PATH = "apps.db"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""
    CREATE TABLE IF NOT EXISTS apps(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        url TEXT NOT NULL UNIQUE,
        one_liner TEXT,
        category TEXT,
        platforms_json TEXT,
        price_model TEXT,
        location_guess TEXT,
        flags_json TEXT,
        indie_score REAL,
        app_of_day_score REAL,
        insight_bullets_json TEXT,
        trend_tags_json TEXT,
        sources_json TEXT,
        first_seen_at TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)
    conn.commit()
    conn.close()

app = Flask(__name__)

@app.before_first_request
def setup():
    init_db()

REQUIRED_FIELDS = ["name", "url"]

def coerce_to_json_str(value, default_empty_array=True):
    if value is None and default_empty_array:
        return json.dumps([])
    if isinstance(value, str):
        s = value.strip()
        # allow passing a JSON string or a comma-separated string
        if s.startswith("[") or s.startswith("{"):
            try:
                parsed = json.loads(s)
                return json.dumps(parsed)
            except Exception:
                pass
        return json.dumps([v.strip() for v in s.split(",") if v.strip()])
    return json.dumps(value)

@app.post("/ingest")
def ingest():
    data = request.get_json(silent=True)
    if not data:
        return jsonify(error="Expected JSON body."), 400

    # Basic required fields
    for f in REQUIRED_FIELDS:
        if f not in data or not str(data[f]).strip():
            return jsonify(error=f"Missing required field '{f}'."), 400

    # Basic absolute URL check
    parsed = urlparse(data["url"])
    if not parsed.scheme or not parsed.netloc:
        return jsonify(error="Field 'url' must be an absolute URL (e.g. https://example.com)."), 400

    record = {
        "name": data["name"].strip(),
        "url": data["url"].strip(),
        "one_liner": (data.get("one_liner") or "").strip(),
        "category": (data.get("category") or "").strip(),
        "platforms_json": coerce_to_json_str(data.get("platforms", [])),
        "price_model": (data.get("price_model") or "").strip(),
        "location_guess": (data.get("location_guess") or "").strip(),
        "flags_json": coerce_to_json_str(data.get("flags", [])),
        "indie_score": float(data.get("indie_score") or 0),
        "app_of_day_score": float(data.get("app_of_day_score") or 0),
        "insight_bullets_json": coerce_to_json_str(data.get("insight_bullets", [])),
        "trend_tags_json": coerce_to_json_str(data.get("trend_tags", [])),
        "sources_json": coerce_to_json_str(data.get("sources", [])),
        "first_seen_at": data.get("first_seen_at") or datetime.utcnow().date().isoformat(),
    }

    try:
        conn = get_db()
        placeholders = ",".join(["?"] * len(record))
        conn.execute(f"""
            INSERT INTO apps ({",".join(record.keys())})
            VALUES ({placeholders})
        """, list(record.values()))
        conn.commit()
        new_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.close()
        return jsonify(id=new_id, status="ok"), 201
    except sqlite3.IntegrityError as e:
        return jsonify(error="Duplicate URL or constraint failed.", detail=str(e)), 409
    except Exception as e:
        return jsonify(error="Server error.", detail=str(e)), 500

@app.get("/apps")
def list_apps():
    q = (request.args.get("q") or "").strip().lower()
    category = (request.args.get("category") or "").strip().lower()

    conn = get_db()
    sql = "SELECT * FROM apps"
    clauses = []
    params = []

    if q:
        clauses.append("(lower(name) LIKE ? OR lower(one_liner) LIKE ?)")
        params += [f"%{q}%", f"%{q}%"]
    if category:
        clauses.append("lower(category)=?")
        params.append(category)

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)

    sql += " ORDER BY datetime(created_at) DESC"

    rows = conn.execute(sql, params).fetchall()
    conn.close()

    items = []
    for r in rows:
        items.append({
            "id": r["id"],
            "name": r["name"],
            "url": r["url"],
            "one_liner": r["one_liner"],
            "category": r["category"],
            "platforms": json.loads(r["platforms_json"] or "[]"),
            "price_model": r["price_model"],
            "location_guess": r["location_guess"],
            "flags": json.loads(r["flags_json"] or "[]"),
            "indie_score": r["indie_score"],
            "app_of_day_score": r["app_of_day_score"],
            "insight_bullets": json.loads(r["insight_bullets_json"] or "[]"),
            "trend_tags": json.loads(r["trend_tags_json"] or "[]"),
            "sources": json.loads(r["sources_json"] or "[]"),
            "first_seen_at": r["first_seen_at"],
            "created_at": r["created_at"],
        })

    return jsonify(items)

if __name__ == "__main__":
    # Replit exposes a PORT env var; default to 8000 for local.
    import os
    port = int(os.environ.get("PORT", "8000"))
    app.run(host="0.0.0.0", port=port)
