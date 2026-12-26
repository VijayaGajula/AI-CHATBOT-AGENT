
"""
CoreBot AI Chatbot Backend
Flask REST API with Gemini integration and JSON conversation storage
"""

import json
import os
import uuid
import urllib.request
import urllib.error
from datetime import datetime

from flask import Flask, jsonify, request
from flask_cors import CORS
from werkzeug.utils import secure_filename
from dotenv import load_dotenv


# Environment configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL", "gemini-3.1-flash-lite"
).strip()

CONVERSATIONS_FILE = os.path.abspath(
    os.path.join(BASE_DIR, "..", "data", "conversations.json")
)

UPLOAD_FOLDER = os.path.abspath(
    os.path.join(BASE_DIR, "..", "data", "uploads")
)

FRONTEND_FOLDER = os.path.abspath(
    os.path.join(BASE_DIR, "..", "frontend")
)

ALLOWED_EXTENSIONS = {
    "txt", "md", "csv", "json", "xml", "yaml", "yml",
    "py", "js", "ts", "html", "css", "java", "c", "cpp",
    "h", "go", "rs", "rb", "php", "sh", "sql", "pdf", "log"
}

MAX_FILE_SIZE_MB = 5
MAX_HISTORY_TURNS = 10
MAX_MSG_CHARS = 60000
MAX_FILE_CHARS = 8000


# Flask setup
app = Flask(
    __name__,
    static_folder=FRONTEND_FOLDER,
    static_url_path=""
)

app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE_MB * 1024 * 1024
CORS(app, origins=["*"])


@app.route("/")
def index():
    return app.send_static_file("index.html")


# Conversation helpers
def load_conversations():
    os.makedirs(os.path.dirname(CONVERSATIONS_FILE), exist_ok=True)

    if (
        not os.path.exists(CONVERSATIONS_FILE)
        or os.path.getsize(CONVERSATIONS_FILE) == 0
    ):
        with open(CONVERSATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)
        return []

    try:
        with open(CONVERSATIONS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    except (json.JSONDecodeError, ValueError):
        try:
            os.rename(
                CONVERSATIONS_FILE,
                CONVERSATIONS_FILE + ".bak"
            )
        except OSError:
            pass

        with open(CONVERSATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)

        return []


def save_conversations(conversations):
    os.makedirs(os.path.dirname(CONVERSATIONS_FILE), exist_ok=True)

    with open(CONVERSATIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(
            conversations,
            f,
            indent=2,
            ensure_ascii=False
        )


def build_message_history(session_id, conversations):
    history = []

    session_convs = [
        c for c in conversations
        if c.get("session_id") == session_id
    ]

    for conv in session_convs[-MAX_HISTORY_TURNS:]:
        history.append({
            "role": "user",
            "parts": [{"text": conv["user_message"]}]
        })

        history.append({
            "role": "model",
            "parts": [{"text": conv["bot_response"]}]
        })

    return history


def truncate_for_gemini(message):
    import re

    def cap_file_block(match):
        header = match.group(1)
        content = match.group(2)

        if len(content) > MAX_FILE_CHARS:
            content = (
                content[:MAX_FILE_CHARS]
                + f"\n... [truncated — {len(match.group(2))} chars total]"
            )

        return header + content

    message = re.sub(
        r"(\[File:[^\]]+\]\n)(.*?)(?=\n\n---|$)",
        cap_file_block,
        message,
        flags=re.DOTALL
    )

    if len(message) > MAX_MSG_CHARS:
        message = (
            message[:MAX_MSG_CHARS]
            + "\n... [message truncated]"
        )

    return message


# Health check
@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat()
    })


# Gemini chat API
@app.route("/api/chat", methods=["POST"])
def chat():

    data = request.get_json(silent=True)

    if not data or not isinstance(data.get("message"), str):
        return jsonify({
            "error": "A valid message is required."
        }), 400

    user_message = data["message"].strip()

    if not user_message:
        return jsonify({
            "error": "Message cannot be empty."
        }), 400

    if not GEMINI_API_KEY:
        print("[ERROR] GEMINI_API_KEY is missing.", flush=True)

        return jsonify({
            "error": "Gemini API key is not configured. Check backend/.env."
        }), 500

    user_message = truncate_for_gemini(user_message)

    session_id = data.get("session_id") or str(uuid.uuid4())
    metadata = data.get("metadata") or {}

    conversations = load_conversations()
    history = build_message_history(session_id, conversations)

    contents = [
        *history,
        {
            "role": "user",
            "parts": [{"text": user_message}]
        }
    ]

    payload = {
        "contents": contents,
        "systemInstruction": {
            "parts": [{
                "text": (
                    "You are CoreBot AI, a helpful, friendly and "
                    "intelligent assistant. Answer clearly and "
                    "concisely. Remember the conversation history."
                )
            }]
        },
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 2048
        }
    }

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )

    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        with urllib.request.urlopen(req, timeout=60) as res:
            response_data = json.loads(
                res.read().decode("utf-8")
            )

        candidates = response_data.get("candidates", [])

        if not candidates:
            print(
                "[ERROR] Gemini returned no candidates:",
                response_data,
                flush=True
            )

            return jsonify({
                "error": "Gemini API returned no response candidates."
            }), 502

        parts = candidates[0].get("content", {}).get("parts", [])

        bot_response = "\n".join(
            part.get("text", "")
            for part in parts
            if part.get("text")
        ).strip()

        if not bot_response:
            return jsonify({
                "error": "Gemini returned empty response content."
            }), 502

        usage_metadata = response_data.get("usageMetadata", {})

        usage = {
            "prompt_tokens": usage_metadata.get("promptTokenCount", 0),
            "completion_tokens": usage_metadata.get("candidatesTokenCount", 0),
            "total_tokens": usage_metadata.get("totalTokenCount", 0)
        }

    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")

        try:
            error_json = json.loads(error_body)
            error_msg = error_json.get("error", {}).get(
                "message", error_body
            )
            error_status = error_json.get("error", {}).get(
                "status", "UNKNOWN"
            )
        except json.JSONDecodeError:
            error_msg = error_body or str(exc)
            error_status = "UNKNOWN"

        print(
            f"[GEMINI API ERROR] HTTP {exc.code} | "
            f"{error_status} | {error_msg}",
            flush=True
        )

        return jsonify({
            "error": f"Gemini API error: {error_msg}"
        }), 502

    except urllib.error.URLError as exc:
        print(
            f"[NETWORK ERROR] {exc.reason}",
            flush=True
        )

        return jsonify({
            "error": "Unable to connect to Gemini API."
        }), 502

    except Exception as exc:
        print(
            f"[UNEXPECTED ERROR] {type(exc).__name__}: {exc}",
            flush=True
        )

        return jsonify({
            "error": "An unexpected backend error occurred."
        }), 500

    # Save successful conversation
    entry = {
        "id": str(uuid.uuid4()),
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "session_id": session_id,
        "user_message": user_message,
        "bot_response": bot_response,
        "metadata": {
            **metadata,
            "model": GEMINI_MODEL,
            "usage": usage
        }
    }

    conversations.append(entry)
    save_conversations(conversations)

    return jsonify({
        "id": entry["id"],
        "session_id": session_id,
        "bot_response": bot_response,
        "timestamp": entry["timestamp"]
    })


# Conversation routes
@app.route("/api/conversations", methods=["GET"])
def get_conversations():
    conversations = load_conversations()

    session_filter = request.args.get("session_id")

    try:
        limit = max(1, min(int(request.args.get("limit", 100)), 1000))
    except ValueError:
        limit = 100

    if session_filter:
        conversations = [
            c for c in conversations
            if c.get("session_id") == session_filter
        ]

    return jsonify(conversations[-limit:])


@app.route("/api/conversations/export", methods=["GET"])
def export_conversations():
    conversations = load_conversations()

    response = app.response_class(
        response=json.dumps(
            conversations,
            indent=2,
            ensure_ascii=False
        ),
        status=200,
        mimetype="application/json"
    )

    response.headers["Content-Disposition"] = (
        "attachment; filename=conversations.json"
    )

    return response


@app.route("/api/conversations/<session_id>", methods=["DELETE"])
def delete_session(session_id):
    conversations = load_conversations()

    original_count = len(conversations)

    conversations = [
        c for c in conversations
        if c.get("session_id") != session_id
    ]

    save_conversations(conversations)

    return jsonify({
        "deleted": original_count - len(conversations),
        "session_id": session_id
    })


@app.route("/api/sessions", methods=["GET"])
def get_sessions():
    conversations = load_conversations()
    sessions = {}

    for conv in conversations:
        sid = conv["session_id"]

        if sid not in sessions:
            sessions[sid] = {
                "session_id": sid,
                "message_count": 0,
                "last_active": conv["timestamp"],
                "first_message": conv["user_message"]
            }

        sessions[sid]["message_count"] += 1
        sessions[sid]["last_active"] = conv["timestamp"]

    return jsonify(
        sorted(
            sessions.values(),
            key=lambda s: s["last_active"],
            reverse=True
        )
    )


# File upload helpers
def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def extract_file_text(filepath, filename):
    ext = filename.rsplit(".", 1)[1].lower() if "." in filename else ""

    if ext == "pdf":
        try:
            import fitz

            doc = fitz.open(filepath)
            text = "\n".join(
                page.get_text() for page in doc
            )
            doc.close()

            return (
                text.strip()
                if text.strip()
                else "(PDF contained no extractable text)"
            )

        except ImportError:
            return "(PDF upload requires PyMuPDF.)"

        except Exception as exc:
            print(f"[PDF ERROR] {exc}", flush=True)
            return "(Could not extract PDF text.)"

    try:
        with open(
            filepath,
            "r",
            encoding="utf-8",
            errors="replace"
        ) as f:
            return f.read()

    except Exception as exc:
        return f"(Could not read file: {exc})"


# Upload route
@app.route("/api/upload", methods=["POST"])
def upload_file():

    if "file" not in request.files:
        return jsonify({
            "error": "No file part in request."
        }), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({
            "error": "No file selected."
        }), 400

    if not allowed_file(file.filename):
        return jsonify({
            "error": "File type not allowed."
        }), 415

    file_bytes = file.read()

    if len(file_bytes) > MAX_FILE_SIZE_MB * 1024 * 1024:
        return jsonify({
            "error": f"File exceeds {MAX_FILE_SIZE_MB} MB limit."
        }), 413

    filename = secure_filename(file.filename)
    file_id = str(uuid.uuid4())

    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

    save_path = os.path.join(
        UPLOAD_FOLDER,
        f"{file_id}_{filename}"
    )

    with open(save_path, "wb") as f:
        f.write(file_bytes)

    content = extract_file_text(save_path, filename)

    preview = content[:300] + (
        "…" if len(content) > 300 else ""
    )

    return jsonify({
        "file_id": file_id,
        "filename": filename,
        "size_bytes": len(file_bytes),
        "content_preview": preview,
        "full_content": content
    }), 200


# Application entry point
if __name__ == "__main__":

    print("[START] CoreBot backend starting...", flush=True)
    print(f"[CONFIG] API key loaded: {bool(GEMINI_API_KEY)}", flush=True)
    print(f"[CONFIG] Model: {GEMINI_MODEL}", flush=True)

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
