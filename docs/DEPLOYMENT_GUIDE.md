# Smart HRMS — Deployment Guide

## 1. Local Deployment (Docker Compose — MySQL 8.0 + Smart HRMS)

```powershell
# 1. Start Exadel CompreFace (optional standalone stack on port 8001)
docker compose -f docker/docker-compose.compreface.yml up -d

# 2. Set production secrets in environment or .env
$env:SECRET_KEY = "replace-with-64-char-random-secret"
$env:SETTINGS_ENCRYPTION_KEY = "replace-with-strong-encryption-key"

# 3. Build & start MySQL 8.0 + Smart HRMS on port 8000
docker compose -f docker/docker-compose.yml up --build -d
```

- Smart HRMS Web App: `http://localhost:8000`
- Swagger API Docs: `http://localhost:8000/docs`
- Exadel CompreFace Admin UI: `http://localhost:8001`

### Configure Per-Company Face Recognition
1. Log into CompreFace UI (`http://localhost:8001`).
2. Create **one Recognition Application/Service per registered company** (ensuring isolated biometric collections).
3. Copy each service's API key.
4. Log into Smart HRMS as that company's **Admin** → **Settings** → **Exadel CompreFace API** → paste the base URL (`http://host.docker.internal:8001` inside Docker, or `http://localhost:8001` when running uvicorn natively) and API key → **Save Settings**.

---

## 2. Bare-Metal / VM Production Checklist

1. **HTTPS / TLS (Required for Browser Camera Access)**
   - Put Nginx, Caddy, or a cloud load balancer in front of Uvicorn/Gunicorn with a valid TLS certificate (browsers block `navigator.mediaDevices.getUserMedia()` on non-localhost HTTP origins).
2. **Database Security**
   - Use a dedicated MySQL 8.0 user with least-privilege access to the `smart_hrms` database.
   - Import `database/schema.sql` and schedule automated daily backups (`mysqldump`).
3. **Environment Hardening**
   - Set `APP_ENV=production` and `DEBUG=false`.
   - Generate strong `SECRET_KEY` and `SETTINGS_ENCRYPTION_KEY` values.
   - Restrict `CORS_ORIGINS` to your exact HTTPS domain(s).
   - Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, and `SMTP_PASSWORD` for real activation and password reset emails.
4. **Biometric Privacy & Compliance**
   - Keep `SAVE_IMAGES_TO_DB=false` on the CompreFace API container.
   - Smart HRMS itself never stores raw biometric face images on disk or in MySQL.
   - Review retention & revocation workflows with your organization's data privacy officer.
5. **Process Supervision**
   - Run multiple workers behind a reverse proxy:
     ```bash
     uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
     ```
