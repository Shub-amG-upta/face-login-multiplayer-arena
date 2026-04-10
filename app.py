import base64
import pymysql
import pymongo
import face_recognition
import numpy as np
import subprocess
from flask import Flask, request, jsonify, session, redirect, url_for, render_template, send_file
from utils.facial_recognition_module import get_face_encoding

app = Flask(__name__)
app.secret_key = "arena_secret_key_change_in_prod"

def get_mysql():
    return pymysql.connect(
        host="localhost",
        user="root",
        password="CHANGE_ME",
        database="arena",
        cursorclass=pymysql.cursors.DictCursor
    )

def get_mongo_encodings():
    """Fetch pre-computed mathematical arrays instead of heavy images."""
    m_client = pymongo.MongoClient("mongodb://localhost:27017")
    pfp_bucket = m_client["arena"]["profile_images"]
    db_encodings = {}
    
    # Only fetch documents that have our new 'encoding' field
    for doc in pfp_bucket.find({"encoding": {"$exists": True}}):
        # Convert the MongoDB list back into a numpy array for the math functions
        db_encodings[doc["uid"]] = np.array(doc["encoding"])
        
    m_client.close()
    return db_encodings

def decode_image(raw_b64):
    """Strip data-URL prefix if present and return bytes."""
    if "," in raw_b64:
        raw_b64 = raw_b64.split(",", 1)[1]
    return base64.b64decode(raw_b64)

@app.route("/")
def index():
    if "uid" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET"])
def login():
    return send_file("login.html")

@app.route("/dashboard")
def dashboard():
    if "uid" not in session:
        return redirect(url_for("login"))
    return f"Welcome to the Arena, {session['name']}! Your UID is {session['uid']}."

# ── Debug endpoint (Lightning Fast Version) ──────────
@app.route("/debug-face", methods=["POST"])
def debug_face():
    data = request.get_json(force=True)
    if not data or "image" not in data:
        return jsonify({"error": "no image"}), 400

    try:
        login_bytes = decode_image(data["image"])
    except Exception as e:
        return jsonify({"error": f"decode failed: {e}"}), 400

    # 1. Encode the webcam frame (Takes ~0.5 seconds)
    login_encoding = get_face_encoding(login_bytes)
    if login_encoding is None:
        return jsonify({
            "face_detected": False,
            "message": "No face detected in your webcam frame. Check lighting."
        })

    # 2. Fetch the pre-computed arrays (Instant)
    db_encodings = get_mongo_encodings()
    
    if not db_encodings:
        return jsonify({
            "face_detected": True,
            "message": "Database is empty of encodings. Run scraper.",
            "db_total": 0, "db_with_face": 0
        })

    # 3. Compare the arrays (Takes milliseconds!)
    results = []
    for uid, enc in db_encodings.items():
        dist = float(face_recognition.face_distance([enc], login_encoding)[0])
        results.append({"uid": uid, "distance": round(dist, 4)})

    best = min(results, key=lambda r: r["distance"])
    return jsonify({
        "face_detected": True,
        "db_total": len(results),
        "db_with_face": len(results),
        "best_match_uid": best["uid"],
        "best_distance": best["distance"],
        "threshold": 0.5,
        "would_match": best["distance"] <= 0.5,
        "message": (
            f"Best match: {best['uid']} at distance {best['distance']}. "
            + ("PASS" if best["distance"] <= 0.5 else "FAIL")
        )
    })

# ── Main login (Lightning Fast Version) ───────────────────────────────────────
@app.route("/login", methods=["POST"])
def login_post():
    data = request.get_json(force=True)
    if not data or "image" not in data:
        return jsonify({"success": False, "message": "No image received."}), 400

    try:
        login_bytes = decode_image(data["image"])
    except Exception as e:
        return jsonify({"success": False, "message": f"Invalid encoding: {e}"}), 400

    login_encoding = get_face_encoding(login_bytes)
    if login_encoding is None:
        return jsonify({"success": False, "message": "No face detected in frame."}), 401

    try:
        db_encodings = get_mongo_encodings()
    except Exception as e:
        return jsonify({"success": False, "message": f"MongoDB error: {e}"}), 500

    if not db_encodings:
        return jsonify({"success": False, "message": "No profiles found."}), 500

    # The massive speed upgrade: Do the math locally instead of using the slow module
    best_match_uid = None
    best_distance = float("inf")
    
    for uid, db_encoding in db_encodings.items():
        distance = face_recognition.face_distance([db_encoding], login_encoding)[0]
        if distance < best_distance:
            best_distance = distance
            best_match_uid = uid

    if best_match_uid is None or best_distance > 0.5:
        return jsonify({
            "success": False,
            "message": "Face detected but no close enough match found."
        }), 401

    try:
        sql_db = get_mysql()
        with sql_db.cursor() as sql_cur:
            sql_cur.execute("SELECT uid, name FROM users WHERE uid = %s", (best_match_uid,))
            user = sql_cur.fetchone()
        if user is None:
            sql_db.close()
            return jsonify({"success": False, "message": "UID not found in MySQL."}), 401
        
        with sql_db.cursor() as sql_cur:
            sql_cur.execute("UPDATE users SET is_online = TRUE WHERE uid = %s", (best_match_uid,))
        sql_db.commit()
        sql_db.close()
    except Exception as e:
        return jsonify({"success": False, "message": f"MySQL error: {e}"}), 500

    session.clear()
    session["uid"] = user["uid"]
    session["name"] = user["name"]

    return jsonify({
        "success": True,
        "uid": user["uid"],
        "name": user["name"],
        "message": "Login successful"
    })

@app.route("/logout", methods=["POST"])
def logout():
    uid = session.get("uid")
    if uid:
        try:
            sql_db = get_mysql()
            with sql_db.cursor() as sql_cur:
                sql_cur.execute("UPDATE users SET is_online = FALSE WHERE uid = %s", (uid,))
            sql_db.commit()
            sql_db.close()
        except Exception:
            pass
    session.clear()
    return redirect(url_for("login"))

if __name__ == "__main__":
    print("\n--- ARENA STARTUP SEQUENCE ---")
    print("Checking database status...")
    try:
        existing = get_mongo_encodings()
        if not existing:
            print("Database is empty. Initiating automatic data scrape...")
            subprocess.run(["uv", "run", "scraper.py"], check=True)
            print("Automatic scrape complete!")
        else:
            print(f"Database ready! Found {len(existing)} pre-computed profiles.")
    except Exception as e:
        print(f"\n[WARNING] DB Check failed: {e}")
        
    print("Launching High-Speed Biometric Login interface...")
    app.run(debug=True, port=5000)
