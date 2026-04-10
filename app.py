import base64
import pymysql
import pymongo
import face_recognition
import numpy as np
from PIL import Image
import io
from flask import Flask, request, jsonify, session, redirect, url_for, render_template, send_file
from utils.facial_recognition_module import find_closest_match, get_face_encoding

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

def get_mongo_images():
    m_client = pymongo.MongoClient("mongodb://localhost:27017")
    pfp_bucket = m_client["arena"]["profile_images"]
    db_images = {}
    for doc in pfp_bucket.find({}, {"uid": 1, "image": 1}):
        db_images[doc["uid"]] = doc["image"]
    m_client.close()
    return db_images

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

# ── Debug endpoint: tells the browser exactly why recognition failed ──────────
@app.route("/debug-face", methods=["POST"])
def debug_face():
    """
    Returns detailed info:
    - whether a face was detected in the webcam frame
    - the closest distance found across all DB images
    - how many DB images have detectable faces
    """
    data = request.get_json(force=True)
    if not data or "image" not in data:
        return jsonify({"error": "no image"}), 400

    try:
        login_bytes = decode_image(data["image"])
    except Exception as e:
        return jsonify({"error": f"decode failed: {e}"}), 400

    # Check face detection in login frame
    login_encoding = get_face_encoding(login_bytes)
    if login_encoding is None:
        return jsonify({
            "face_detected": False,
            "message": "No face detected in your webcam frame. Check lighting and make sure your face is clearly visible."
        })

    # Load DB images and compute distances
    db_images = get_mongo_images()
    results = []
    for uid, img_data in db_images.items():
        enc = get_face_encoding(img_data)
        if enc is None:
            results.append({"uid": uid, "has_face": False, "distance": None})
            continue
        dist = float(face_recognition.face_distance([enc], login_encoding)[0])
        results.append({"uid": uid, "has_face": True, "distance": round(dist, 4)})

    results_with_face = [r for r in results if r["has_face"]]
    if not results_with_face:
        return jsonify({
            "face_detected": True,
            "message": "Your face was detected but NO profile images in the DB have a detectable face. Re-run the scraper.",
            "db_total": len(results),
            "db_with_face": 0
        })

    best = min(results_with_face, key=lambda r: r["distance"])
    return jsonify({
        "face_detected": True,
        "db_total": len(results),
        "db_with_face": len(results_with_face),
        "best_match_uid": best["uid"],
        "best_distance": best["distance"],
        "threshold": 0.5,
        "would_match": best["distance"] <= 0.5,
        "message": (
            f"Best match: {best['uid']} at distance {best['distance']}. "
            + ("PASS — within threshold." if best["distance"] <= 0.5
               else f"FAIL — need ≤ 0.5, got {best['distance']}. Try better lighting or face the camera directly.")
        )
    })

# ── Main login ────────────────────────────────────────────────────────────────
@app.route("/login", methods=["POST"])
def login_post():
    data = request.get_json(force=True)
    if not data or "image" not in data:
        return jsonify({"success": False, "message": "No image received."}), 400

    try:
        login_bytes = decode_image(data["image"])
    except Exception as e:
        return jsonify({"success": False, "message": f"Invalid image encoding: {e}"}), 400

    # First check: is a face even detected?
    login_encoding = get_face_encoding(login_bytes)
    if login_encoding is None:
        return jsonify({
            "success": False,
            "message": "No face detected in frame. Improve lighting and centre your face."
        }), 401

    try:
        db_images = get_mongo_images()
    except Exception as e:
        return jsonify({"success": False, "message": f"MongoDB error: {e}"}), 500

    if not db_images:
        return jsonify({"success": False, "message": "No profiles found. Run scraper first."}), 500

    matched_uid = find_closest_match(login_bytes, db_images)

    if matched_uid is None:
        return jsonify({
            "success": False,
            "message": "Face detected but no close enough match found. Try the Debug button to see your distance score."
        }), 401

    try:
        sql_db = get_mysql()
        with sql_db.cursor() as sql_cur:
            sql_cur.execute("SELECT uid, name FROM users WHERE uid = %s", (matched_uid,))
            user = sql_cur.fetchone()
        if user is None:
            sql_db.close()
            return jsonify({"success": False, "message": "UID not found in MySQL."}), 401
        with sql_db.cursor() as sql_cur:
            sql_cur.execute("UPDATE users SET is_online = TRUE WHERE uid = %s", (matched_uid,))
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
    app.run(debug=True, port=5000)