import base64, hashlib, hmac, json, os, re, secrets, time
from datetime import datetime, timezone, timedelta
from pathlib import Path

def _load_env_files():
    """Load .env (backend/.env, repo-root .env, cwd .env) without overriding real env vars."""
    try:
        from dotenv import load_dotenv
    except Exception:
        return
    here = Path(__file__).resolve()
    for cand in (here.parents[1] / ".env", here.parents[2] / ".env", Path.cwd() / ".env"):
        try:
            if cand.exists(): load_dotenv(cand, override=False)
        except Exception: pass
_load_env_files()

SECRET = os.getenv("JWT_SECRET", "dev-insecure-change-me")
def now(): return datetime.now(timezone.utc)

class Settings:
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./codeatlas.db")
    STORAGE_DIR = Path(os.getenv("STORAGE_DIR", "./data/repos"))
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    CELERY_ENABLED = os.getenv("CELERY_ENABLED", "false").lower() in ("1","true","yes")
    AI_PROVIDER = os.getenv("AI_PROVIDER", "none").lower()  # none|groq|openai|gemini|fake
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    GROQ_CHAT_MODEL = os.getenv("GROQ_CHAT_MODEL", "") or GROQ_MODEL
    GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    OPENAI_EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
    # Embeddings are provider-independent from chat: auto = gemini (free) > openai > local hashing.
    AI_EMBEDDING_PROVIDER = os.getenv("AI_EMBEDDING_PROVIDER", "auto").lower()  # auto|gemini|openai|local
    GEMINI_EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")
    GEMINI_EMBED_DIM = int(os.getenv("GEMINI_EMBED_DIM", "768"))
    AI_TIMEOUT = int(os.getenv("AI_TIMEOUT", "60"))
    AI_MAX_RETRIES = int(os.getenv("AI_MAX_RETRIES", "3"))
    AI_PROFILE_RETRIES = int(os.getenv("AI_PROFILE_RETRIES", "2"))  # attempts per file (fallback is cheap)
    AI_PROFILE_WORKERS = int(os.getenv("AI_PROFILE_WORKERS", "4"))
    AI_CONTEXT_CHARS = int(os.getenv("AI_CONTEXT_CHARS", "6000"))
    GROQ_REASONING_EFFORT = os.getenv("GROQ_REASONING_EFFORT", "low")  # low|medium|high|"" for gpt-oss
    GROQ_RPM = int(os.getenv("GROQ_RPM", "0"))  # 0 = off; set from your Groq console limits
    GROQ_TPM = int(os.getenv("GROQ_TPM", "0"))
    AI_MAX_FILES = int(os.getenv("AI_MAX_FILES", "0"))  # 0 = unlimited LLM profile calls per analysis
    AI_PROMPT_VERSION = os.getenv("AI_PROMPT_VERSION", "v2")
    MAX_UPLOAD = int(os.getenv("MAX_UPLOAD_BYTES", "52428800"))
    MAX_EXPANDED = int(os.getenv("MAX_EXPANDED_BYTES", "209715200"))
    MAX_FILES = int(os.getenv("MAX_FILES", "5000"))
    CORS = [c.strip() for c in os.getenv("CORS_ORIGINS","http://localhost:5173").split(",") if c.strip()]

def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000)
    return "pbkdf2$"+base64.b64encode(salt).decode()+"$"+base64.b64encode(dk).decode()
def verify_password(pw: str, stored: str) -> bool:
    try:
        _, s, h = stored.split("$",2)
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), base64.b64decode(s), 200_000)
        return hmac.compare_digest(base64.b64encode(dk).decode(), h)
    except Exception: return False

def _b64(b: bytes): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def _ub(s: str): return base64.urlsafe_b64decode(s + "="*(-len(s)%4))
def make_token(user_id: str, email: str) -> str:
    header = _b64(json.dumps({"alg":"HS256","typ":"JWT"}).encode())
    payload = _b64(json.dumps({"sub":user_id,"email":email,"exp":int(time.time())+60*60*24*7}).encode())
    sig = _b64(hmac.new(SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"
def read_token(token: str):
    try:
        h,p,s = token.split(".")
        exp_sig = _b64(hmac.new(SECRET.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(exp_sig, s): return None
        data = json.loads(_ub(p))
        if data.get("exp",0) < time.time(): return None
        return data
    except Exception: return None

SECRET_PATTERNS = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{16,}"), "sk-[REDACTED]"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "[REDACTED]"),
    (re.compile(r"(?i)(api[_-]?key|password|passwd|secret|token)(\s*[:=]\s*['\"])[^'\"]+(['\"])"), r"\1\2[REDACTED]\3"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S), "[REDACTED PRIVATE KEY]"),
]
def redact(text: str) -> str:
    for pat, repl in SECRET_PATTERNS: text = pat.sub(repl, text)
    return text
