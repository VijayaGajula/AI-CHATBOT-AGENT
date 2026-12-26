"""
CoreBot AI — Streamlit Web App
Powered by Google Gemini with multi-session history and file upload support.
"""

import html
import http.client
import json
import os
import re
import uuid
import urllib.error
import urllib.request
from datetime import datetime, timezone

import streamlit as st
from dotenv import load_dotenv


# ── Configuration ─────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, "backend", ".env"))
load_dotenv(os.path.join(BASE_DIR, ".env"))

CONVERSATIONS_FILE = os.path.join(BASE_DIR, "data", "conversations.json")

ALLOWED_EXTENSIONS = [
    "txt", "md", "csv", "json", "xml", "yaml", "yml",
    "py", "js", "ts", "html", "css", "java", "c", "cpp",
    "h", "go", "rs", "rb", "php", "sh", "sql", "pdf", "log",
]

MAX_FILE_SIZE_MB = 5
MAX_HISTORY_TURNS = 10
MAX_MSG_CHARS = 60000
MAX_FILE_CHARS = 8000

SUGGESTIONS = [
    ("🔬", "Explain quantum computing in simple terms", "Explain quantum computing in simple terms"),
    ("🐍", "Write a Python function to sort dictionaries", "Write a Python function to sort a list of dictionaries by a key"),
    ("🌐", "Best practices for REST API design", "What are the best practices for REST API design?"),
    ("💡", "Brainstorm AI startup ideas", "Help me brainstorm startup ideas in the AI space"),
]

LOGO_SVG = """
<svg width="{size}" height="{size}" viewBox="0 0 28 28" fill="none" xmlns="http://www.w3.org/2000/svg">
  <circle cx="14" cy="14" r="13" stroke="url(#cbGrad_{uid})" stroke-width="2"/>
  <path d="M8 14 L14 8 L20 14 L14 20 Z" fill="url(#cbGrad_{uid})" opacity="0.9"/>
  <circle cx="14" cy="14" r="3" fill="white"/>
  <defs>
    <linearGradient id="cbGrad_{uid}" x1="0" y1="0" x2="28" y2="28">
      <stop offset="0%" stop-color="#7c3aed"/>
      <stop offset="100%" stop-color="#06b6d4"/>
    </linearGradient>
  </defs>
</svg>
"""


def get_config_with_source(key: str, default: str = "") -> tuple[str, str]:
    """Read config from Streamlit Secrets first, then environment variables."""
    def _clean(raw: str) -> str:
        val = str(raw).strip().strip('"').strip("'").strip()
        if key == "GEMINI_API_KEY" and val.startswith("GEMINI_API_KEY="):
            val = val.split("=", 1)[1].strip().strip('"').strip("'").strip()
        return val

    try:
        if key in st.secrets:
            val = _clean(st.secrets[key])
            if val:
                return val, "st.secrets"
    except Exception:
        pass
    env_val = _clean(os.getenv(key, default))
    return env_val, "env" if os.getenv(key) is not None else "default"


def get_config(key: str, default: str = "") -> str:
    val, _ = get_config_with_source(key, default)
    return val


def format_model_label(model_id: str) -> str:
    """Convert model ID like 'gemini-3.1-flash-lite' to 'Gemini 3.1 Flash Lite'."""
    parts = [p for p in model_id.split("-") if p]
    return " ".join(p.capitalize() if p.isalpha() else p for p in parts) or model_id


GEMINI_API_KEY = get_config("GEMINI_API_KEY", "")
GEMINI_MODEL = get_config("GEMINI_MODEL", "gemini-3.1-flash-lite")


# ── Page Setup & Custom Styles ────────────────────────────────────────────────
st.set_page_config(
    page_title="CoreBot AI — Chat",
    page_icon="◆",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      .stApp {
        background:
          radial-gradient(circle at 12% 18%, rgba(124, 58, 237, 0.16), transparent 36%),
          radial-gradient(circle at 88% 82%, rgba(6, 182, 212, 0.14), transparent 38%),
          #0a0c14;
      }

      section[data-testid="stSidebar"] {
        background: rgba(14, 17, 29, 0.96);
        border-right: 1px solid rgba(255, 255, 255, 0.08);
      }

      .cb-brand {
        display: flex;
        align-items: center;
        gap: 10px;
        margin-bottom: 14px;
      }
      .cb-brand-text {
        font-size: 1.35rem;
        font-weight: 700;
        background: linear-gradient(135deg, #a78bfa, #22d3ee);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        letter-spacing: -0.02em;
      }

      .cb-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 12px 18px;
        margin-bottom: 16px;
        background: rgba(18, 22, 38, 0.72);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        backdrop-filter: blur(12px);
      }
      .cb-title {
        font-size: 1.15rem;
        font-weight: 600;
        color: #f8fafc;
        margin: 0;
        line-height: 1.3;
      }
      .cb-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        margin-top: 4px;
        padding: 3px 10px;
        font-size: 0.76rem;
        font-weight: 500;
        color: #cbd5e1;
        background: rgba(124, 58, 237, 0.16);
        border: 1px solid rgba(124, 58, 237, 0.35);
        border-radius: 999px;
      }
      .cb-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background: #22c55e;
        box-shadow: 0 0 8px rgba(34, 197, 94, 0.75);
        display: inline-block;
      }
      .cb-dot-warn {
        background: #f59e0b;
        box-shadow: 0 0 8px rgba(245, 158, 11, 0.75);
      }

      .cb-welcome {
        text-align: center;
        padding: 36px 16px 20px 16px;
      }
      .cb-welcome h2 {
        font-size: 1.9rem;
        font-weight: 700;
        color: #f8fafc;
        margin: 14px 0 6px 0;
      }
      .cb-welcome p {
        color: #94a3b8;
        font-size: 0.98rem;
        margin: 0;
      }

      .cb-status {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 0.82rem;
        color: #cbd5e1;
        padding: 8px 10px;
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.07);
        border-radius: 10px;
        margin-top: 10px;
      }

      div[data-testid="stChatMessage"] {
        background: rgba(18, 22, 38, 0.65);
        border: 1px solid rgba(255, 255, 255, 0.07);
        border-radius: 14px;
        padding: 12px 16px;
      }

      .cb-file-tag {
        display: inline-block;
        font-size: 0.76rem;
        padding: 2px 8px;
        margin: 0 6px 6px 0;
        border-radius: 8px;
        color: #bae6fd;
        background: rgba(6, 182, 212, 0.14);
        border: 1px solid rgba(6, 182, 212, 0.3);
      }

      div.stButton > button {
        border-radius: 10px;
        border: 1px solid rgba(255, 255, 255, 0.1);
        transition: all 0.15s ease;
      }
      div.stButton > button:hover {
        border-color: rgba(124, 58, 237, 0.65);
      }
    </style>
    """,
    unsafe_allow_html=True,
)


# ── Storage Helpers ───────────────────────────────────────────────────────────
def load_conversations_from_disk() -> list:
    if not os.path.exists(CONVERSATIONS_FILE) or os.path.getsize(CONVERSATIONS_FILE) == 0:
        return []
    try:
        with open(CONVERSATIONS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (json.JSONDecodeError, ValueError, OSError):
        return []


def save_conversations_to_disk(conversations: list) -> None:
    try:
        os.makedirs(os.path.dirname(CONVERSATIONS_FILE), exist_ok=True)
        with open(CONVERSATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(conversations, f, indent=2, ensure_ascii=False)
    except OSError:
        # Cloud filesystems may be ephemeral or read-only; session state still persists.
        pass


def get_sessions(conversations: list) -> list:
    sessions = {}
    for conv in conversations:
        sid = conv.get("session_id")
        if not sid:
            continue
        if sid not in sessions:
            sessions[sid] = {
                "session_id": sid,
                "message_count": 0,
                "last_active": conv.get("timestamp", ""),
                "first_message": conv.get("user_message", "Conversation"),
            }
        sessions[sid]["message_count"] += 1
        sessions[sid]["last_active"] = conv.get("timestamp", sessions[sid]["last_active"])
    return sorted(sessions.values(), key=lambda s: s["last_active"], reverse=True)


def session_title(first_message: str) -> str:
    clean = re.sub(r"\[File:[^\]]+\]\n.*?(?=\n\n---|$)", "", first_message, flags=re.DOTALL).strip()
    clean = clean.replace("---", "").strip()
    text = clean or first_message.strip() or "New Conversation"
    return (text[:34] + "…") if len(text) > 34 else text


# ── File & Gemini Helpers ─────────────────────────────────────────────────────
def extract_uploaded_text(uploaded_file) -> str:
    name = uploaded_file.name
    ext = name.rsplit(".", 1)[1].lower() if "." in name else ""
    data = uploaded_file.getvalue()

    if len(data) > MAX_FILE_SIZE_MB * 1024 * 1024:
        return f"(File exceeds {MAX_FILE_SIZE_MB} MB limit.)"

    if ext == "pdf":
        try:
            import fitz

            doc = fitz.open(stream=data, filetype="pdf")
            text = "\n".join(page.get_text() for page in doc)
            doc.close()
            return text.strip() if text.strip() else "(PDF contained no extractable text)"
        except ImportError:
            return "(PDF upload requires PyMuPDF.)"
        except Exception as exc:
            return f"(Could not extract PDF text: {exc})"

    return data.decode("utf-8", errors="replace")


def truncate_for_gemini(message: str) -> str:
    def cap_file_block(match):
        header, content = match.group(1), match.group(2)
        if len(content) > MAX_FILE_CHARS:
            content = content[:MAX_FILE_CHARS] + f"\n... [truncated — {len(match.group(2))} chars total]"
        return header + content

    message = re.sub(
        r"(\[File:[^\]]+\]\n)(.*?)(?=\n\n---|$)",
        cap_file_block,
        message,
        flags=re.DOTALL,
    )
    if len(message) > MAX_MSG_CHARS:
        message = message[:MAX_MSG_CHARS] + "\n... [message truncated]"
    return message


def build_message_history(session_id: str, conversations: list) -> list:
    history = []
    session_convs = [c for c in conversations if c.get("session_id") == session_id]
    for conv in session_convs[-MAX_HISTORY_TURNS:]:
        history.append({"role": "user", "parts": [{"text": conv["user_message"]}]})
        history.append({"role": "model", "parts": [{"text": conv["bot_response"]}]})
    return history


def call_gemini(user_message: str, session_id: str, conversations: list) -> tuple[str, dict]:
    api_key, key_source = get_config_with_source("GEMINI_API_KEY", "")
    model = get_config("GEMINI_MODEL", "gemini-3.1-flash-lite")

    if not api_key:
        raise RuntimeError(
            "Gemini API key is not configured. Add GEMINI_API_KEY in Streamlit Secrets "
            "(Settings → Secrets) or in backend/.env for local runs."
        )

    contents = [
        *build_message_history(session_id, conversations),
        {"role": "user", "parts": [{"text": user_message}]},
    ]

    payload = {
        "contents": contents,
        "systemInstruction": {
            "parts": [
                {
                    "text": (
                        "You are CoreBot AI, a helpful, friendly and "
                        "intelligent assistant. Answer clearly and "
                        "concisely. Remember the conversation history."
                    )
                }
            ]
        },
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 2048,
        },
    }

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent"
    )
    body = json.dumps(payload).encode("utf-8")

    prefix_kind = "AQ." if api_key.startswith("AQ.") else ("AIza" if api_key.startswith("AIza") else "other")
    diag = f"HTTP {{code}} | source={key_source} | len={len(api_key)} | prefix={prefix_kind} | model={model}"

    last_exc = None
    for attempt in range(2):
        try:
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as res:
                response_data = json.loads(res.read().decode("utf-8"))
            break
        except http.client.RemoteDisconnected as exc:
            last_exc = exc
            if attempt == 1:
                raise RuntimeError("Connection to Gemini API closed unexpectedly. Please retry.") from exc
        except urllib.error.HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")
            reason = ""
            try:
                err_obj = json.loads(error_body).get("error", {})
                error_msg = err_obj.get("message", error_body)
                details = err_obj.get("details") or []
                for d in details:
                    if isinstance(d, dict) and d.get("reason"):
                        reason = d["reason"]
                        break
            except json.JSONDecodeError:
                error_msg = error_body or str(exc)
            reason_part = f" | reason={reason}" if reason else ""
            raise RuntimeError(
                f"Gemini API error: {error_msg} ({diag.format(code=exc.code)}{reason_part})"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Unable to connect to Gemini API: {exc.reason}") from exc
    else:
        raise RuntimeError(f"Unable to reach Gemini API: {last_exc}")

    candidates = response_data.get("candidates", [])
    if not candidates:
        raise RuntimeError("Gemini API returned no response candidates.")

    parts = candidates[0].get("content", {}).get("parts", [])
    bot_response = "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()
    if not bot_response:
        raise RuntimeError("Gemini returned empty response content.")

    usage_meta = response_data.get("usageMetadata", {})
    usage = {
        "prompt_tokens": usage_meta.get("promptTokenCount", 0),
        "completion_tokens": usage_meta.get("candidatesTokenCount", 0),
        "total_tokens": usage_meta.get("totalTokenCount", 0),
    }
    return bot_response, usage


def render_user_message(raw_message: str) -> None:
    """Render attached file tags cleanly separate from the user's prompt text."""
    file_headers = re.findall(r"\[File:\s*([^\]]+)\]", raw_message)
    if file_headers:
        tags_html = "".join(
            f'<span class="cb-file-tag">📎 {html.escape(name.strip())}</span>'
            for name in file_headers
        )
        st.markdown(tags_html, unsafe_allow_html=True)
        display_text = raw_message.split("\n\n---\n\n")[-1] if "\n\n---\n\n" in raw_message else raw_message
        display_text = re.sub(r"\[File:[^\]]+\]\n.*", "", display_text, flags=re.DOTALL).strip()
        if display_text:
            st.markdown(display_text)
    else:
        st.markdown(raw_message)


def process_submission(prompt_text: str, uploaded_files: list) -> None:
    prompt_text = (prompt_text or "").strip()
    file_blocks = []

    for f in uploaded_files or []:
        extracted = extract_uploaded_text(f)
        file_blocks.append(f"[File: {f.name}]\n{extracted}")

    if not prompt_text and not file_blocks:
        return

    if file_blocks:
        combined = "\n\n---\n\n".join(file_blocks)
        full_message = f"{combined}\n\n---\n\n{prompt_text}" if prompt_text else combined
    else:
        full_message = prompt_text

    full_message = truncate_for_gemini(full_message)
    sid = st.session_state.current_session_id

    with st.chat_message("user"):
        render_user_message(full_message)

    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            try:
                bot_response, usage = call_gemini(full_message, sid, st.session_state.conversations)
            except Exception as exc:
                st.error(f"⚠️ {exc}")
                return
        st.markdown(bot_response)

    entry = {
        "id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "session_id": sid,
        "user_message": full_message,
        "bot_response": bot_response,
        "metadata": {
            "model": GEMINI_MODEL,
            "usage": usage,
            "source": "streamlit",
        },
    }
    st.session_state.conversations.append(entry)
    save_conversations_to_disk(st.session_state.conversations)
    st.rerun()


# ── Initialize Session State ──────────────────────────────────────────────────
if "conversations" not in st.session_state:
    st.session_state.conversations = load_conversations_from_disk()

if "current_session_id" not in st.session_state:
    st.session_state.current_session_id = str(uuid.uuid4())

if "pending_suggestion" not in st.session_state:
    st.session_state.pending_suggestion = None


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown(
        f'<div class="cb-brand">{LOGO_SVG.format(size=28, uid="side")}<span class="cb-brand-text">CoreBot</span></div>',
        unsafe_allow_html=True,
    )

    if st.button("＋ New Conversation", use_container_width=True, type="primary"):
        st.session_state.current_session_id = str(uuid.uuid4())
        st.session_state.pending_suggestion = None
        st.rerun()

    st.markdown("")
    search_query = st.text_input(
        "Search conversations",
        placeholder="Search conversations…",
        label_visibility="collapsed",
    ).strip().lower()

    sessions = get_sessions(st.session_state.conversations)
    if search_query:
        sessions = [
            s for s in sessions
            if search_query in s["first_message"].lower()
            or search_query in session_title(s["first_message"]).lower()
        ]

    st.caption("PREVIOUS SESSIONS" if sessions else "No saved conversations yet")

    for s in sessions:
        sid = s["session_id"]
        is_active = sid == st.session_state.current_session_id
        label = session_title(s["first_message"])
        col_open, col_del = st.columns([5, 1])
        with col_open:
            if st.button(
                f"{'● ' if is_active else ''}{label}",
                key=f"open_{sid}",
                use_container_width=True,
                help=f"{s['message_count']} message(s)",
            ):
                st.session_state.current_session_id = sid
                st.session_state.pending_suggestion = None
                st.rerun()
        with col_del:
            if st.button("🗑", key=f"del_{sid}", help="Delete conversation"):
                st.session_state.conversations = [
                    c for c in st.session_state.conversations if c.get("session_id") != sid
                ]
                save_conversations_to_disk(st.session_state.conversations)
                if sid == st.session_state.current_session_id:
                    st.session_state.current_session_id = str(uuid.uuid4())
                st.rerun()

    st.divider()

    export_payload = json.dumps(st.session_state.conversations, indent=2, ensure_ascii=False)
    st.download_button(
        "⬇ Export JSON",
        data=export_payload,
        file_name="conversations.json",
        mime="application/json",
        use_container_width=True,
    )

    if GEMINI_API_KEY:
        status_html = '<div class="cb-status"><span class="cb-dot"></span><span>Gemini API ready</span></div>'
    else:
        status_html = '<div class="cb-status"><span class="cb-dot cb-dot-warn"></span><span>API key missing</span></div>'
    st.markdown(status_html, unsafe_allow_html=True)


# ── Main Chat Area ────────────────────────────────────────────────────────────
active_messages = [
    c for c in st.session_state.conversations
    if c.get("session_id") == st.session_state.current_session_id
]

active_title = (
    session_title(active_messages[0]["user_message"])
    if active_messages
    else "New Conversation"
)

dot_class = "cb-dot" if GEMINI_API_KEY else "cb-dot cb-dot-warn"
model_label = format_model_label(GEMINI_MODEL)

header_col, clear_col = st.columns([9, 1.4])
with header_col:
    st.markdown(
        f"""
        <div class="cb-header">
          <div>
            <div class="cb-title">{html.escape(active_title)}</div>
            <div class="cb-badge">
              <span class="{dot_class}"></span>
              <span>{html.escape(model_label)}</span>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with clear_col:
    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    if st.button("🗑 Clear", use_container_width=True, disabled=not active_messages, help="Clear this chat"):
        sid = st.session_state.current_session_id
        st.session_state.conversations = [
            c for c in st.session_state.conversations if c.get("session_id") != sid
        ]
        save_conversations_to_disk(st.session_state.conversations)
        st.rerun()

if not GEMINI_API_KEY:
    st.warning(
        "GEMINI_API_KEY is not set. On Streamlit Community Cloud, open **App Settings → Secrets** "
        "and add:\n```toml\nGEMINI_API_KEY = \"your_key_here\"\nGEMINI_MODEL = \"gemini-3.1-flash-lite\"\n```"
    )

# Welcome screen or message history
if not active_messages and not st.session_state.pending_suggestion:
    st.markdown(
        f"""
        <div class="cb-welcome">
          {LOGO_SVG.format(size=56, uid="main")}
          <h2>How can I help you today?</h2>
          <p>Powered by Google {html.escape(model_label)} — ask me anything!</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    row1 = st.columns(2)
    row2 = st.columns(2)
    card_cols = [row1[0], row1[1], row2[0], row2[1]]
    for col, (icon, label, prompt_val) in zip(card_cols, SUGGESTIONS):
        with col:
            if st.button(f"{icon}  {label}", key=f"sug_{label}", use_container_width=True):
                st.session_state.pending_suggestion = prompt_val
                st.rerun()
else:
    for conv in active_messages:
        with st.chat_message("user"):
            render_user_message(conv["user_message"])
        with st.chat_message("assistant"):
            st.markdown(conv["bot_response"])

# Execute suggestion click if queued
if st.session_state.pending_suggestion:
    queued = st.session_state.pending_suggestion
    st.session_state.pending_suggestion = None
    process_submission(queued, [])

# Chat input with native multi-file upload
submitted = st.chat_input(
    "Message CoreBot AI…",
    max_chars=4000,
    accept_file="multiple",
    file_type=ALLOWED_EXTENSIONS,
    max_upload_size=MAX_FILE_SIZE_MB,
)

if submitted:
    if isinstance(submitted, str):
        process_submission(submitted, [])
    else:
        process_submission(getattr(submitted, "text", ""), getattr(submitted, "files", []))
