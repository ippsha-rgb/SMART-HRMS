FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

# Pure-Python stack (PyMySQL, bcrypt, cryptography wheels) — no gcc/mysqlclient bloat needed
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --upgrade pip \
    && pip install -r backend/requirements.txt \
    && groupadd -r hrms && useradd -r -g hrms -d /app -s /sbin/nologin hrms

COPY backend ./backend
COPY frontend ./frontend
COPY database ./database

RUN mkdir -p /app/backend/uploads/profiles \
    && chown -R hrms:hrms /app

USER hrms
WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '8000'); r = urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health', timeout=4); assert r.status == 200"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
