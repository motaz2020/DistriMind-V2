import os, subprocess, sys, time, urllib.request, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PY = ROOT / ".venv312" / "Scripts" / "python.exe"
BACKEND = ROOT / "backend"
STREAMLIT = ROOT / "frontend" / "streamlit"

env_backend = os.environ.copy()
env_backend.update({
    "DATABASE_URL": "sqlite+aiosqlite:///./local_dev.db",
    "CHECKPOINTER_BACKEND": "memory",
    "REDIS_ENABLED": "false",
    "LLM_PROVIDER": "none",
    "RAG_ENABLED": "false",
    "APP_ENV": "development",
    "SECRET_KEY": "local-dev-secret-key-change-me-32chars-minimum",
    "DEBUG": "true",
    "CORS_ORIGINS": "http://localhost:3000,http://localhost:8501,http://127.0.0.1:8501,http://localhost:8000,http://127.0.0.1:8000",
    "AUTH_EXPOSE_RESET_TOKEN": "true",
    "LOG_JSON": "false",
    "LOG_LEVEL": "INFO",
})

env_streamlit = os.environ.copy()
env_streamlit["DISTRIMIND_API_URL"] = "http://127.0.0.1:8000/api/v1"

backend_out = open(BACKEND / "uvicorn.out.log", "ab", buffering=0)
backend_err = open(BACKEND / "uvicorn.err.log", "ab", buffering=0)
streamlit_out = open(STREAMLIT / "streamlit.out.log", "ab", buffering=0)
streamlit_err = open(STREAMLIT / "streamlit.err.log", "ab", buffering=0)

backend = subprocess.Popen(
    [str(VENV_PY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
    cwd=str(BACKEND), env=env_backend, stdout=backend_out, stderr=backend_err,
    creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
)
print(f"backend_pid={backend.pid}", flush=True)

# wait for health
ready = False
for i in range(30):
    time.sleep(2)
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/health/ready", timeout=3) as r:
            body = r.read().decode()
            print(f"health_status={r.status}", flush=True)
            print(body[:500], flush=True)
            ready = True
            break
    except Exception as e:
        if i % 5 == 0:
            print(f"waiting... {e}", flush=True)

if not ready:
    print("BACKEND_NOT_READY", flush=True)
    sys.exit(2)

streamlit = subprocess.Popen(
    [str(VENV_PY), "-m", "streamlit", "run", "app.py", "--server.port=8501", "--server.address=127.0.0.1", "--server.headless=true"],
    cwd=str(STREAMLIT), env=env_streamlit, stdout=streamlit_out, stderr=streamlit_err,
    creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
)
print(f"streamlit_pid={streamlit.pid}", flush=True)

# wait for streamlit
up = False
for i in range(30):
    time.sleep(2)
    try:
        with urllib.request.urlopen("http://127.0.0.1:8501", timeout=3) as r:
            print(f"streamlit_status={r.status}", flush=True)
            up = True
            break
    except Exception as e:
        if i % 5 == 0:
            print(f"waiting streamlit... {e}", flush=True)

print(f"READY={ready} STREAMLIT_UP={up}", flush=True)
print("URLS: backend=http://127.0.0.1:8000/docs streamlit=http://127.0.0.1:8501 health=http://127.0.0.1:8000/health/ready", flush=True)
