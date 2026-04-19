import base64
import json
import os
import subprocess
import threading
import uuid
from dataclasses import dataclass, field

import face_recognition
import numpy as np
import pymongo
import pymysql
from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, request, send_file, session, url_for
from flask_sock import Sock

from utils.facial_recognition_module import get_face_encoding

app = Flask(__name__)
app.secret_key = "arena_secret_key_change_in_prod"
sock = Sock(app)
load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRESENCE_GRACE_SECONDS = 2.0
WIN_LINES = (
    (0, 1, 2),
    (3, 4, 5),
    (6, 7, 8),
    (0, 3, 6),
    (1, 4, 7),
    (2, 5, 8),
    (0, 4, 8),
    (2, 4, 6),
)

STATE_LOCK = threading.RLock()
SEND_LOCK = threading.RLock()
LOBBY_CONNECTIONS = {}
GAME_CONNECTIONS = {}
GAME_SOCKET_USERS = {}
CHALLENGES = {}
ROOMS = {}
USER_ROOM = {}


@dataclass
class GameRoom:
    room_id: str
    players: list[str]
    names: dict[str, str]
    board: list[str] = field(default_factory=lambda: [""] * 9)
    next_turn: str = ""
    winner: str | None = None
    draw: bool = False
    winning_line: list[int] = field(default_factory=list)
    closed: bool = False


def get_mysql():
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", "CHANGE_ME"),
        database=os.getenv("MYSQL_DATABASE", "arena"),
        cursorclass=pymysql.cursors.DictCursor,
    )


def get_mongo_encodings():
    """Fetch pre-computed mathematical arrays instead of heavy images."""
    m_client = pymongo.MongoClient("mongodb://localhost:27017")
    pfp_bucket = m_client["arena"]["profile_images"]
    db_encodings = {}

    for doc in pfp_bucket.find({"encoding": {"$exists": True}}):
        db_encodings[doc["uid"]] = np.array(doc["encoding"])

    m_client.close()
    return db_encodings


def get_online_users():
    sql_db = get_mysql()
    try:
        with sql_db.cursor() as sql_cur:
            sql_cur.execute(
                """
                SELECT uid, name
                FROM users
                WHERE is_online = TRUE
                ORDER BY name ASC, uid ASC
                """
            )
            return sql_cur.fetchall()
    finally:
        sql_db.close()


def set_user_online_status(uid, is_online):
    sql_db = get_mysql()
    try:
        with sql_db.cursor() as sql_cur:
            sql_cur.execute(
                "UPDATE users SET is_online = %s WHERE uid = %s",
                (bool(is_online), uid),
            )
        sql_db.commit()
    finally:
        sql_db.close()


def decode_image(raw_b64):
    """Strip data-URL prefix if present and return bytes."""
    if "," in raw_b64:
        raw_b64 = raw_b64.split(",", 1)[1]
    return base64.b64decode(raw_b64)


def safe_send(ws, payload):
    message = payload if isinstance(payload, str) else json.dumps(payload)
    with SEND_LOCK:
        ws.send(message)


def register_connection(registry, key, ws):
    with STATE_LOCK:
        registry.setdefault(key, set()).add(ws)


def unregister_connection(registry, key, ws):
    with STATE_LOCK:
        sockets = registry.get(key)
        if not sockets:
            return
        sockets.discard(ws)
        if not sockets:
            registry.pop(key, None)


def snapshot_connections(registry, key=None):
    with STATE_LOCK:
        if key is not None:
            return list(registry.get(key, set()))

        sockets = []
        for group in registry.values():
            sockets.extend(group)
        return sockets


def send_many(sockets, payload):
    stale = []
    for ws in sockets:
        try:
            safe_send(ws, payload)
        except Exception:
            stale.append(ws)
    return stale


def broadcast_presence():
    payload = {
        "type": "presence_snapshot",
        "users": get_online_users(),
    }
    send_many(snapshot_connections(LOBBY_CONNECTIONS), payload)


def schedule_presence_reconcile(uid):
    timer = threading.Timer(PRESENCE_GRACE_SECONDS, reconcile_presence, args=(uid,))
    timer.daemon = True
    timer.start()


def reconcile_presence(uid):
    with STATE_LOCK:
        lobby_alive = bool(LOBBY_CONNECTIONS.get(uid))
        game_alive = uid in GAME_SOCKET_USERS.values()

    if lobby_alive or game_alive:
        return

    cancel_user_challenges(uid, reason="User went offline.")
    room_id = user_in_room(uid)
    if room_id:
        handle_forfeit(room_id, uid, "Opponent disconnected.")

    try:
        set_user_online_status(uid, False)
    except Exception:
        return

    broadcast_presence()


def cancel_user_challenges(uid, reason=None):
    notifications = []
    with STATE_LOCK:
        doomed_ids = [
            challenge_id
            for challenge_id, challenge in CHALLENGES.items()
            if uid in (challenge["challenger_uid"], challenge["challenged_uid"])
        ]
        for challenge_id in doomed_ids:
            challenge = CHALLENGES.pop(challenge_id)
            notifications.append((challenge, challenge_id))

    for challenge, challenge_id in notifications:
        other_uid = (
            challenge["challenged_uid"]
            if challenge["challenger_uid"] == uid
            else challenge["challenger_uid"]
        )
        send_many(
            snapshot_connections(LOBBY_CONNECTIONS, other_uid),
            {
                "type": "challenge_cancelled",
                "challenge_id": challenge_id,
                "by_uid": uid,
                "reason": reason or "Challenge is no longer available.",
            },
        )


def room_symbol(room, uid):
    return "X" if room.players[0] == uid else "O"


def room_payload(room, uid):
    return {
        "type": "game_state",
        "room_id": room.room_id,
        "board": room.board,
        "your_symbol": room_symbol(room, uid),
        "next_turn": room.next_turn,
        "is_your_turn": room.next_turn == uid and not room.winner and not room.draw,
        "players": [
            {"uid": player_uid, "name": room.names[player_uid], "symbol": room_symbol(room, player_uid)}
            for player_uid in room.players
        ],
        "winner": room.winner,
        "draw": room.draw,
        "winning_line": room.winning_line,
        "game_over": bool(room.winner or room.draw or room.closed),
    }


def broadcast_room_state(room):
    sockets = snapshot_connections(GAME_CONNECTIONS, room.room_id)
    with STATE_LOCK:
        socket_users = {ws: GAME_SOCKET_USERS.get(ws) for ws in sockets}

    for ws, uid in socket_users.items():
        if not uid:
            continue
        try:
            safe_send(ws, room_payload(room, uid))
        except Exception:
            continue


def resolve_winner(board):
    for line in WIN_LINES:
        a, b, c = line
        if board[a] and board[a] == board[b] == board[c]:
            return board[a], list(line)
    return None, []


def update_match_elo(uid_1, uid_2, score_1, score_2):
    sql_db = get_mysql()
    try:
        with sql_db.cursor() as sql_cur:
            sql_cur.execute("SELECT uid, elo_rating FROM users WHERE uid IN (%s, %s)", (uid_1, uid_2))
            records = sql_cur.fetchall()
            ratings = {r["uid"]: r.get("elo_rating", 1200) for r in records}
            
            r1 = ratings.get(uid_1, 1200)
            r2 = ratings.get(uid_2, 1200)
            
            e1 = 1 / (1 + 10 ** ((r2 - r1) / 400))
            e2 = 1 / (1 + 10 ** ((r1 - r2) / 400))
            
            new_r1 = max(0, int(round(r1 + 32 * (score_1 - e1))))
            new_r2 = max(0, int(round(r2 + 32 * (score_2 - e2))))
            
            sql_cur.execute("UPDATE users SET elo_rating = %s WHERE uid = %s", (new_r1, uid_1))
            sql_cur.execute("UPDATE users SET elo_rating = %s WHERE uid = %s", (new_r2, uid_2))
        sql_db.commit()
    except Exception as e:
        print(f"Error updating elo: {e}")
    finally:
        sql_db.close()


def handle_forfeit(room_id, departed_uid, reason):
    with STATE_LOCK:
        room = ROOMS.get(room_id)
        if not room or room.closed or room.winner or room.draw or departed_uid not in room.players:
            return

        winner_uid = next(uid for uid in room.players if uid != departed_uid)
        room.winner = winner_uid
        room.closed = True
        for uid in room.players:
            USER_ROOM.pop(uid, None)

    update_match_elo(winner_uid, departed_uid, 1.0, 0.0)

    send_many(
        snapshot_connections(GAME_CONNECTIONS, room_id),
        {
            "type": "opponent_disconnected",
            "winner": winner_uid,
            "message": reason,
            "board": room.board,
        },
    )


def user_in_room(uid):
    with STATE_LOCK:
        return USER_ROOM.get(uid)


def build_match_payload(room_id):
    with STATE_LOCK:
        room = ROOMS[room_id]
        return {
            "type": "match_found",
            "room_id": room.room_id,
            "players": [
                {"uid": uid, "name": room.names[uid], "symbol": room_symbol(room, uid)}
                for uid in room.players
            ],
        }


def send_lobby_error(uid, message):
    send_many(
        snapshot_connections(LOBBY_CONNECTIONS, uid),
        {"type": "error", "message": message},
    )


@app.route("/")
def index():
    session["requires_verification"] = True
    return redirect(url_for("login"))


@app.route("/login", methods=["GET"])
def login():
    session["requires_verification"] = True
    return send_file(os.path.join(BASE_DIR, "login.html"))


@app.route("/styles.css")
def login_styles():
    return send_file(os.path.join(BASE_DIR, "style.css"))


@app.route("/script.js")
def login_script():
    return send_file(os.path.join(BASE_DIR, "script.js"))


@app.route("/dashboard")
def dashboard():
    if "uid" not in session or session.get("requires_verification"):
        return redirect(url_for("login"))
    return redirect(url_for("lobby_page"))


@app.route("/lobby")
def lobby_page():
    if "uid" not in session or session.get("requires_verification"):
        return redirect(url_for("login"))
    return send_file(os.path.join(BASE_DIR, "frontend", "lobby.html"))


@app.route("/lobby.css")
def lobby_styles():
    return send_file(os.path.join(BASE_DIR, "frontend", "lobby.css"))


@app.route("/lobby.js")
def lobby_script():
    return send_file(os.path.join(BASE_DIR, "frontend", "lobby.js"))


@app.route("/game/<room_id>")
def game_page(room_id):
    if "uid" not in session or session.get("requires_verification"):
        return redirect(url_for("login"))
    if user_in_room(session["uid"]) != room_id:
        return redirect(url_for("lobby_page"))
    return send_file(os.path.join(BASE_DIR, "frontend", "game.html"))


@app.route("/game.css")
def game_styles():
    return send_file(os.path.join(BASE_DIR, "frontend", "game.css"))


@app.route("/game.js")
def game_script():
    return send_file(os.path.join(BASE_DIR, "frontend", "game.js"))


@app.route("/api/me")
def api_me():
    if "uid" not in session or session.get("requires_verification"):
        return jsonify({"authenticated": False}), 401

    return jsonify(
        {
            "authenticated": True,
            "uid": session["uid"],
            "name": session["name"],
            "room_id": user_in_room(session["uid"]),
        }
    )


@app.route("/leaderboard")
def leaderboard_page():
    if "uid" not in session or session.get("requires_verification"):
        return redirect(url_for("login"))
    return send_file(os.path.join(BASE_DIR, "frontend", "leaderboard.html"))


@app.route("/leaderboard.css")
def leaderboard_styles():
    return send_file(os.path.join(BASE_DIR, "frontend", "leaderboard.css"))


@app.route("/leaderboard.js")
def leaderboard_script():
    return send_file(os.path.join(BASE_DIR, "frontend", "leaderboard.js"))


@app.route("/api/leaderboard")
def api_leaderboard():
    sql_db = get_mysql()
    try:
        with sql_db.cursor() as sql_cur:
            sql_cur.execute(
                """
                SELECT uid, name, COALESCE(elo_rating, 1200) as elo_rating
                FROM users
                ORDER BY elo_rating DESC, name ASC
                """
            )
            return jsonify(sql_cur.fetchall())
    finally:
        sql_db.close()


@app.route("/debug-face", methods=["POST"])
def debug_face():
    data = request.get_json(force=True)
    if not data or "image" not in data:
        return jsonify({"error": "no image"}), 400

    try:
        login_bytes = decode_image(data["image"])
    except Exception as exc:
        return jsonify({"error": f"decode failed: {exc}"}), 400
    login_encoding = get_face_encoding(login_bytes)
    if login_encoding is None:
        return jsonify(
            {
                "face_detected": False,
                "message": "No face detected in your webcam frame. Check lighting.",
            }
        )

    db_encodings = get_mongo_encodings()

    if not db_encodings:
        return jsonify(
            {
                "face_detected": True,
                "message": "Database is empty of encodings. Run scraper.",
                "db_total": 0,
                "db_with_face": 0,
            }
        )

    results = []
    for uid, enc in db_encodings.items():
        dist = float(face_recognition.face_distance([enc], login_encoding)[0])
        results.append({"uid": uid, "distance": round(dist, 4)})

    best = min(results, key=lambda result: result["distance"])
    return jsonify(
        {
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
            ),
        }
    )


@app.route("/login", methods=["POST"])
def login_post():
    data = request.get_json(force=True)
    if not data or "image" not in data:
        return jsonify({"success": False, "message": "No image received."}), 400

    try:
        login_bytes = decode_image(data["image"])
    except Exception as exc:
        return jsonify({"success": False, "message": f"Invalid encoding: {exc}"}), 400

    login_encoding = get_face_encoding(login_bytes)
    if login_encoding is None:
        return jsonify({"success": False, "message": "No face detected in frame."}), 401

    try:
        db_encodings = get_mongo_encodings()
    except Exception as exc:
        return jsonify({"success": False, "message": f"MongoDB error: {exc}"}), 500

    if not db_encodings:
        return jsonify({"success": False, "message": "No profiles found."}), 500

    best_match_uid = None
    best_distance = float("inf")

    for uid, db_encoding in db_encodings.items():
        distance = face_recognition.face_distance([db_encoding], login_encoding)[0]
        if distance < best_distance:
            best_distance = distance
            best_match_uid = uid

    if best_match_uid is None or best_distance > 0.5:
        return jsonify(
            {
                "success": False,
                "message": "Face detected but no close enough match found.",
            }
        ), 401

    try:
        sql_db = get_mysql()
        with sql_db.cursor() as sql_cur:
            sql_cur.execute("SELECT uid, name FROM users WHERE uid = %s", (best_match_uid,))
            user = sql_cur.fetchone()
            if user is None:
                return jsonify({"success": False, "message": "UID not found in MySQL."}), 401

            sql_cur.execute("UPDATE users SET is_online = TRUE WHERE uid = %s", (best_match_uid,))
        sql_db.commit()
    except Exception as exc:
        return jsonify({"success": False, "message": f"MySQL error: {exc}"}), 500
    finally:
        try:
            sql_db.close()
        except Exception:
            pass

    # Re-use existing session keys, merely mark as verified
    session["uid"] = user["uid"]
    session["name"] = user["name"]
    session.pop("requires_verification", None)
    broadcast_presence()

    return jsonify(
        {
            "success": True,
            "uid": user["uid"],
            "name": user["name"],
            "redirect_url": url_for("lobby_page"),
            "message": "Login successful",
        }
    )


@app.route("/logout", methods=["POST"])
def logout():
    uid = session.get("uid")
    if uid:
        cancel_user_challenges(uid, reason="User went offline.")
        room_id = user_in_room(uid)
        if room_id:
            handle_forfeit(room_id, uid, "Opponent disconnected.")
        try:
            set_user_online_status(uid, False)
        except Exception:
            pass
        broadcast_presence()

    session.clear()

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"success": True, "redirect_url": url_for("login")})
    return redirect(url_for("login"))


@sock.route("/ws/lobby")
def lobby_socket(ws):
    uid = session.get("uid")
    name = session.get("name")
    if not uid or not name:
        ws.close()
        return

    register_connection(LOBBY_CONNECTIONS, uid, ws)
    safe_send(
        ws,
        {
            "type": "presence_snapshot",
            "users": get_online_users(),
            "self": {"uid": uid, "name": name},
            "room_id": user_in_room(uid),
        },
    )

    try:
        while True:
            raw = ws.receive()
            if raw is None:
                break

            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                safe_send(ws, {"type": "error", "message": "Malformed websocket message."})
                continue

            msg_type = message.get("type")

            if msg_type == "challenge_user":
                target_uid = message.get("target_uid")
                if not target_uid or target_uid == uid:
                    safe_send(ws, {"type": "error", "message": "Pick a valid opponent."})
                    continue
                if user_in_room(uid) or user_in_room(target_uid):
                    safe_send(ws, {"type": "error", "message": "One of those players is already in a match."})
                    continue

                online_uids = {user["uid"] for user in get_online_users()}
                if target_uid not in online_uids:
                    safe_send(ws, {"type": "error", "message": "That player is no longer online."})
                    continue

                challenge_id = uuid.uuid4().hex[:10]
                challenge = {
                    "challenger_uid": uid,
                    "challenger_name": name,
                    "challenged_uid": target_uid,
                }
                with STATE_LOCK:
                    CHALLENGES[challenge_id] = challenge

                safe_send(
                    ws,
                    {
                        "type": "challenge_sent",
                        "challenge_id": challenge_id,
                        "target_uid": target_uid,
                    },
                )
                send_many(
                    snapshot_connections(LOBBY_CONNECTIONS, target_uid),
                    {
                        "type": "challenge_received",
                        "challenge_id": challenge_id,
                        "challenger_uid": uid,
                        "challenger_name": name,
                    },
                )

            elif msg_type == "accept_challenge":
                challenge_id = message.get("challenge_id")
                with STATE_LOCK:
                    challenge = CHALLENGES.get(challenge_id)
                    if not challenge or challenge["challenged_uid"] != uid:
                        challenge = None
                    elif user_in_room(challenge["challenger_uid"]) or user_in_room(uid):
                        challenge = None
                    else:
                        room_id = uuid.uuid4().hex[:8]
                        room = GameRoom(
                            room_id=room_id,
                            players=[challenge["challenger_uid"], uid],
                            names={
                                challenge["challenger_uid"]: challenge["challenger_name"],
                                uid: name,
                            },
                            next_turn=challenge["challenger_uid"],
                        )
                        ROOMS[room_id] = room
                        USER_ROOM[challenge["challenger_uid"]] = room_id
                        USER_ROOM[uid] = room_id

                        doomed = [
                            cid
                            for cid, item in CHALLENGES.items()
                            if challenge["challenger_uid"] in (item["challenger_uid"], item["challenged_uid"])
                            or uid in (item["challenger_uid"], item["challenged_uid"])
                        ]
                        for cid in doomed:
                            CHALLENGES.pop(cid, None)

                if not challenge:
                    safe_send(ws, {"type": "error", "message": "That challenge is no longer available."})
                    continue

                payload = build_match_payload(room_id)
                send_many(snapshot_connections(LOBBY_CONNECTIONS, challenge["challenger_uid"]), payload)
                send_many(snapshot_connections(LOBBY_CONNECTIONS, uid), payload)

            elif msg_type == "decline_challenge":
                challenge_id = message.get("challenge_id")
                with STATE_LOCK:
                    challenge = CHALLENGES.get(challenge_id)
                    if challenge and challenge["challenged_uid"] == uid:
                        CHALLENGES.pop(challenge_id, None)
                    else:
                        challenge = None

                if challenge:
                    send_many(
                        snapshot_connections(LOBBY_CONNECTIONS, challenge["challenger_uid"]),
                        {
                            "type": "challenge_declined",
                            "challenge_id": challenge_id,
                            "target_uid": uid,
                            "target_name": name,
                        },
                    )

            elif msg_type == "cancel_challenge":
                challenge_id = message.get("challenge_id")
                with STATE_LOCK:
                    challenge = CHALLENGES.get(challenge_id)
                    if challenge and challenge["challenger_uid"] == uid:
                        CHALLENGES.pop(challenge_id, None)
                    else:
                        challenge = None

                if challenge:
                    send_many(
                        snapshot_connections(LOBBY_CONNECTIONS, challenge["challenged_uid"]),
                        {
                            "type": "challenge_cancelled",
                            "challenge_id": challenge_id,
                            "by_uid": uid,
                            "reason": "Challenge was withdrawn.",
                        },
                    )

    finally:
        unregister_connection(LOBBY_CONNECTIONS, uid, ws)
        schedule_presence_reconcile(uid)


@sock.route("/ws/game/<room_id>")
def game_socket(ws, room_id):
    uid = session.get("uid")
    name = session.get("name")
    if not uid or not name:
        ws.close()
        return

    with STATE_LOCK:
        room = ROOMS.get(room_id)
        if not room or uid not in room.players:
            ws.close()
            return

    register_connection(GAME_CONNECTIONS, room_id, ws)
    with STATE_LOCK:
        GAME_SOCKET_USERS[ws] = uid
    safe_send(ws, room_payload(room, uid))

    try:
        while True:
            raw = ws.receive()
            if raw is None:
                break

            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                safe_send(ws, {"type": "invalid_move", "reason": "Malformed websocket message."})
                continue

            if message.get("type") != "make_move":
                continue

            cell = message.get("cell")
            if not isinstance(cell, int) or not 0 <= cell <= 8:
                safe_send(ws, {"type": "invalid_move", "reason": "That square does not exist."})
                continue

            with STATE_LOCK:
                room = ROOMS.get(room_id)
                if not room or room.closed:
                    safe_send(ws, {"type": "invalid_move", "reason": "This match is already over."})
                    continue
                if room.winner or room.draw:
                    safe_send(ws, {"type": "invalid_move", "reason": "The match has already finished."})
                    continue
                if room.next_turn != uid:
                    safe_send(ws, {"type": "invalid_move", "reason": "Wait for your turn."})
                    continue
                if room.board[cell]:
                    safe_send(ws, {"type": "invalid_move", "reason": "That square is already occupied."})
                    continue

                room.board[cell] = room_symbol(room, uid)
                winner_symbol, winning_line = resolve_winner(room.board)
                if winner_symbol:
                    room.winner = uid
                    room.winning_line = winning_line
                    room.closed = True
                    for player_uid in room.players:
                        USER_ROOM.pop(player_uid, None)
                    other_uid = next(p for p in room.players if p != uid)
                    update_match_elo(uid, other_uid, 1.0, 0.0)
                elif "" not in room.board:
                    room.draw = True
                    room.closed = True
                    for player_uid in room.players:
                        USER_ROOM.pop(player_uid, None)
                    other_uid = next(p for p in room.players if p != uid)
                    update_match_elo(uid, other_uid, 0.5, 0.5)
                else:
                    room.next_turn = next(player_uid for player_uid in room.players if player_uid != uid)

                room_snapshot = room

            broadcast_room_state(room_snapshot)

    finally:
        unregister_connection(GAME_CONNECTIONS, room_id, ws)
        with STATE_LOCK:
            GAME_SOCKET_USERS.pop(ws, None)
        handle_forfeit(room_id, uid, "Opponent disconnected.")
        schedule_presence_reconcile(uid)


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
    except Exception as exc:
        print(f"\n[WARNING] DB Check failed: {exc}")

    print("Launching synchronized biometric arena...")
    app.run(debug=True, port=5000)
