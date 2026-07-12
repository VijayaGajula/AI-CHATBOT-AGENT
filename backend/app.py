"""
"CoreBot Chatbot Backend"
Flask REST API with OpenAI GPT integration and JSON conversation storage
"""

import json
import os
import uuid
from datetime import datetime

from flask import Flask, jsonify, request
from flask_cors import CORS
from werkzeug.utils import secure_filename
import urllib.request
import urllib.error

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL   = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
CONVERSATIONS_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "conversations.json")
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "..", "data", "uploads")

# Allowed file extensions and their MIME types
ALLOWED_EXTENSIONS = {
    'txt', 'md', 'csv', 'json', 'xml', 'yaml', 'yml',
    'py', 'js', 'ts', 'html', 'css', 'java', 'c', 'cpp',
    'h', 'go', 'rs', 'rb', 'php', 'sh', 'sql',
    'pdf', 'log'
}
MAX_FILE_SIZE_MB = 5

# ─── App Setup ────────────────────────────────────────────────────────────────
app = Flask(__name__, static_folder="../frontend", static_url_path="")
CORS(app, origins=["*"])

@app.route("/")
def index():
    """Serve the frontend index.html."""
    return app.send_static_file("index.html")

# ─── Helpers ──────────────────────────────────────────────────────────────────

def load_conversations() -> list:
    """Load all conversations from the JSON store."""
    os.makedirs(os.path.dirname(CONVERSATIONS_FILE), exist_ok=True)
    if not os.path.exists(CONVERSATIONS_FILE) or os.path.getsize(CONVERSATIONS_FILE) == 0:
        with open(CONVERSATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)
        return []
    try:
        with open(CONVERSATIONS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, ValueError):
        # Backup and reset if corrupted
        try:
            if os.path.exists(CONVERSATIONS_FILE):
                os.rename(CONVERSATIONS_FILE, CONVERSATIONS_FILE + ".bak")
        except Exception:
            pass
        with open(CONVERSATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)
        return []


def save_conversations(conversations: list) -> None:
    """Persist conversations list back to the JSON file."""
    os.makedirs(os.path.dirname(CONVERSATIONS_FILE), exist_ok=True)
    with open(CONVERSATIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(conversations, f, indent=2, ensure_ascii=False)


# Maximum history turns to send (each turn = 1 user + 1 model message)
MAX_HISTORY_TURNS = 10
# Maximum characters in the user message sent to Gemini
MAX_MSG_CHARS     = 60_000
# Maximum characters kept from any single file block inside a message
MAX_FILE_CHARS    = 8_000


def build_message_history(session_id: str, conversations: list) -> list[dict]:
    """Reconstruct recent chat history for a session (capped at MAX_HISTORY_TURNS)."""
    history = []
    session_convs = [c for c in conversations if c["session_id"] == session_id]
    # Keep only the most recent N turns to stay within free-tier token limits
    recent = session_convs[-MAX_HISTORY_TURNS:]
    for conv in recent:
        history.append({
            "role": "user",
            "parts": [{"text": conv["user_message"]}]
        })
        history.append({
            "role": "model",
            "parts": [{"text": conv["bot_response"]}]
        })
    return history


def truncate_for_gemini(message: str) -> str:
    """
    Prevent quota overruns by:
    1. Capping each [File: ...] block to MAX_FILE_CHARS characters.
    2. Capping the total message to MAX_MSG_CHARS characters.
    """
    import re

    def cap_file_block(match):
        header = match.group(1)   # e.g. "[File: foo.py (12 KB)]\n"
        content = match.group(2)  # the file text
        if len(content) > MAX_FILE_CHARS:
            content = content[:MAX_FILE_CHARS] + f"\n... [truncated — {len(match.group(2))} chars total]"
        return header + content

    # Match [File: ...] blocks (produced by the frontend)
    message = re.sub(
        r'(\[File:[^\]]+\]\n)(.*?)(?=\n\n---|$)',
        cap_file_block,
        message,
        flags=re.DOTALL
    )

    if len(message) > MAX_MSG_CHARS:
        message = message[:MAX_MSG_CHARS] + "\n... [message truncated to stay within token limits]"

    return message


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.route("/api/health", methods=["GET"])
def health():
    """Health-check endpoint."""
    return jsonify({"status": "ok", "timestamp": datetime.utcnow().isoformat()})


@app.route("/api/chat", methods=["POST"])
def chat():
    """
    Send a message and get an AI response from Gemini.
    Body: { "message": str, "session_id": str (optional), "metadata": dict (optional) }
    """
    data = request.get_json(silent=True)
    if not data or not data.get("message", "").strip():
        return jsonify({"error": "Field 'message' is required and cannot be empty."}), 400

    user_message = data["message"].strip()
    # ── Truncate before sending to Gemini to prevent quota errors ──────────────
    user_message = truncate_for_gemini(user_message)
    session_id   = data.get("session_id") or str(uuid.uuid4())
    metadata     = data.get("metadata", {})

    conversations = load_conversations()
    history       = build_message_history(session_id, conversations)

    # Gemini REST payload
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
                    "You are CoreBot AI, a brilliant, helpful, and friendly assistant. "
                    "You answer questions clearly and concisely, adapting your tone to the user. "
                    "You remember the conversation history provided."
                )
            }]
        },
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 2048
        }
    }

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"

    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req) as res:
            response_data = json.loads(res.read().decode("utf-8"))

        candidates = response_data.get("candidates", [])
        if not candidates:
            return jsonify({"error": "Gemini API returned no response candidates."}), 502
        
        parts = candidates[0].get("content", {}).get("parts", [])
        if not parts:
            return jsonify({"error": "Gemini API returned empty response content."}), 502

        bot_response = parts[0].get("text", "").strip()
        usage_metadata = response_data.get("usageMetadata", {})
        usage = {
            "prompt_tokens":     usage_metadata.get("promptTokenCount", 0),
            "completion_tokens": usage_metadata.get("candidatesTokenCount", 0),
            "total_tokens":      usage_metadata.get("totalTokenCount", 0),
        }
    except Exception as exc:
        # Handle details from HTTPError if available
        error_msg = str(exc)
        if isinstance(exc, urllib.error.HTTPError):
            try:
                error_body = exc.read().decode("utf-8")
                error_json = json.loads(error_body)
                error_msg = error_json.get("error", {}).get("message", error_msg)
            except Exception:
                pass
        return jsonify({"error": f"Gemini API error: {error_msg}"}), 502

    # Persist conversation entry
    entry = {
        "id":           str(uuid.uuid4()),
        "timestamp":    datetime.utcnow().isoformat() + "Z",
        "session_id":   session_id,
        "user_message": user_message,
        "bot_response": bot_response,
        "metadata":     {**metadata, "model": GEMINI_MODEL, "usage": usage},
    }
    conversations.append(entry)
    save_conversations(conversations)

    return jsonify({
        "id":           entry["id"],
        "session_id":   session_id,
        "bot_response": bot_response,
        "timestamp":    entry["timestamp"],
    })


@app.route("/api/conversations", methods=["GET"])
def get_conversations():
    """
    Retrieve conversation history.
    Query params:
      ?session_id=<id>  – filter by session
      ?limit=<n>        – last N entries (default 100)
    """
    conversations = load_conversations()
    session_filter = request.args.get("session_id")
    limit          = int(request.args.get("limit", 100))

    if session_filter:
        conversations = [c for c in conversations if c["session_id"] == session_filter]

    return jsonify(conversations[-limit:])


@app.route("/api/conversations/export", methods=["GET"])
def export_conversations():
    """Download the raw conversations.json file."""
    conversations = load_conversations()
    response = app.response_class(
        response=json.dumps(conversations, indent=2, ensure_ascii=False),
        status=200,
        mimetype="application/json",
    )
    response.headers["Content-Disposition"] = "attachment; filename=conversations.json"
    return response


@app.route("/api/conversations/<session_id>", methods=["DELETE"])
def delete_session(session_id: str):
    """Delete all conversations for a given session."""
    conversations = load_conversations()
    original_count = len(conversations)
    conversations = [c for c in conversations if c["session_id"] != session_id]
    save_conversations(conversations)
    deleted = original_count - len(conversations)
    return jsonify({"deleted": deleted, "session_id": session_id})


@app.route("/api/sessions", methods=["GET"])
def get_sessions():
    """Return a list of unique session IDs with their message counts."""
    conversations = load_conversations()
    sessions: dict = {}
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

    return jsonify(sorted(sessions.values(), key=lambda s: s["last_active"], reverse=True))


# ─── File Upload ──────────────────────────────────────────────────────────────

def allowed_file(filename: str) -> bool:
    """Check if the file extension is in the allowed set."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def extract_file_text(filepath: str, filename: str) -> str:
    """Extract readable text content from uploaded file."""
    ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''

    # Try PDF extraction via PyMuPDF if available
    if ext == 'pdf':
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(filepath)
            text = '\n'.join(page.get_text() for page in doc)
            doc.close()
            return text.strip() if text.strip() else "(PDF contained no extractable text)"
        except ImportError:
            return "(PDF upload requires PyMuPDF: pip install pymupdf)"
        except Exception as exc:
            return f"(Could not extract PDF text: {exc})"

    # All other allowed files: read as UTF-8 text
    try:
        with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
            return f.read()
    except Exception as exc:
        return f"(Could not read file: {exc})"


@app.route("/api/upload", methods=["POST"])
def upload_file():
    """
    Upload a file and extract its text content.
    Returns: { file_id, filename, size_bytes, content_preview, full_content }
    """
    if 'file' not in request.files:
        return jsonify({"error": "No file part in request."}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No file selected."}), 400

    if not allowed_file(file.filename):
        return jsonify({
            "error": f"File type not allowed. Supported: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        }), 415

    # Read into memory first to check size
    file_bytes = file.read()
    if len(file_bytes) > MAX_FILE_SIZE_MB * 1024 * 1024:
        return jsonify({"error": f"File exceeds the {MAX_FILE_SIZE_MB} MB size limit."}), 413

    filename = secure_filename(file.filename)
    file_id  = str(uuid.uuid4())
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    save_path = os.path.join(UPLOAD_FOLDER, f"{file_id}_{filename}")

    with open(save_path, 'wb') as f:
        f.write(file_bytes)

    content = extract_file_text(save_path, filename)
    # Truncate preview shown in toast/UI
    preview = content[:300] + ('…' if len(content) > 300 else '')

    return jsonify({
        "file_id":        file_id,
        "filename":       filename,
        "size_bytes":     len(file_bytes),
        "content_preview": preview,
        "full_content":   content,
    }), 200


# ─── Entry Point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("[START] CoreBot Chatbot backend starting on http://localhost:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)
