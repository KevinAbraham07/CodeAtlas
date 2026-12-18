"""Dev launcher with a SAFE reloader.

Plain `uvicorn --reload` from backend/ watches the whole folder — including
data/repos clones and SQLite WAL files churned by analysis — and restarts the
worker mid-job, wedging imports. This launcher scopes reload to app/ only.
Usage:  python run.py [--reload] [--port 8000]
"""
import os, sys
import uvicorn

if __name__ == "__main__":
    reload = "--reload" in sys.argv
    port = int(os.getenv("PORT", "8000"))
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    uvicorn.run("app.main:app", host="0.0.0.0", port=port,
                reload=reload, reload_dirs=["app"] if reload else None)
