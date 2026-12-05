$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root '.venv312\Scripts\python.exe'
$backend = Join-Path $root 'backend'
$streamlitDir = Join-Path $root 'frontend\streamlit'

# Backend env
$env:DATABASE_URL = 'sqlite+aiosqlite:///./local_dev.db'
$env:CHECKPOINTER_BACKEND = 'memory'
$env:REDIS_ENABLED = 'false'
$env:LLM_PROVIDER = 'none'
$env:RAG_ENABLED = 'false'
$env:APP_ENV = 'development'
$env:SECRET_KEY = 'local-dev-secret-key-change-me-32chars-minimum'
$env:DEBUG = 'true'
$env:CORS_ORIGINS = 'http://localhost:3000,http://localhost:8501,http://127.0.0.1:8501,http://localhost:8000,http://127.0.0.1:8000'
$env:AUTH_EXPOSE_RESET_TOKEN = 'true'
$env:LOG_JSON = 'false'
$env:LOG_LEVEL = 'INFO'

$backendOut = Join-Path $backend 'uvicorn.out.log'
$backendErr = Join-Path $backend 'uvicorn.err.log'
$backendProc = Start-Process -FilePath $py -ArgumentList @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000') -WorkingDirectory $backend -RedirectStandardOutput $backendOut -RedirectStandardError $backendErr -PassThru -WindowStyle Hidden
Write-Output "BACKEND_PID=$($backendProc.Id)"

# Streamlit env
$env:DISTRIMIND_API_URL = 'http://127.0.0.1:8000/api/v1'
$stOut = Join-Path $streamlitDir 'streamlit.out.log'
$stErr = Join-Path $streamlitDir 'streamlit.err.log'
$stProc = Start-Process -FilePath $py -ArgumentList @('-m','streamlit','run','app.py','--server.port=8501','--server.address=127.0.0.1','--server.headless=true') -WorkingDirectory $streamlitDir -RedirectStandardOutput $stOut -RedirectStandardError $stErr -PassThru -WindowStyle Hidden
Write-Output "STREAMLIT_PID=$($stProc.Id)"
