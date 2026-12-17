"""Set test env BEFORE any app module is imported (pytest loads conftest first).

Without this, Settings (read at import time in app.core) binds SQLAlchemy to the
developer's real codeatlas.db depending on test-module import order.
"""
import os

os.environ["DATABASE_URL"] = "sqlite:///./test_codeatlas.db"
os.environ["STORAGE_DIR"] = "./test_data/repos"
os.environ["AI_PROVIDER"] = "none"
# Isolate tests from the developer's real .env (dotenv loads it at app import;
# empty-but-present env vars win over .env values with override=False).
for _k in ("GROQ_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"):
    os.environ[_k] = ""
