from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import BASE_DIR, settings
from app.core.database import Base, SessionLocal, engine
from app.models import *  # noqa: F401,F403
from app.routers import (
    attendance,
    auth,
    company,
    dashboards,
    departments,
    employees,
    face,
    leaves,
    notifications,
    payroll,
    projects,
    reports,
    tasks,
)
from app.routers.helpers import ensure_roles_and_permissions


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure database schema & RBAC roles exist when running against a fresh DB
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            ensure_roles_and_permissions(db)
            db.commit()
        finally:
            db.close()
    except Exception:
        # Defer DB connection error until request time when DB isn't booted yet
        pass
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="Smart HRMS API",
    description="AI-Powered Multi-Company Human Resource Management System with Exadel CompreFace integration.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    if settings.DEBUG:
        return JSONResponse(status_code=500, content={"detail": str(exc)})
    return JSONResponse(status_code=500, content={"detail": "An internal server error occurred."})


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.get("/api/health", tags=["System"])
def api_health():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": "1.0.0",
    }


# Register all API routers
app.include_router(auth.router)
app.include_router(company.router)
app.include_router(departments.router)
app.include_router(employees.router)
app.include_router(face.router)
app.include_router(attendance.router)
app.include_router(leaves.router)
app.include_router(payroll.router)
app.include_router(projects.router)
app.include_router(tasks.router)
app.include_router(dashboards.router)
app.include_router(notifications.router)
app.include_router(reports.router)

# Serve profile photo uploads (biometric images are never saved)
uploads_root = Path(BASE_DIR) / "backend" / "uploads"
uploads_root.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(uploads_root)), name="uploads")

# Serve responsive frontend HTML/CSS/JS
frontend_dir = Path(BASE_DIR) / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
else:
    @app.get("/")
    def root():
        return {"message": "Smart HRMS API is running. Visit /docs for interactive API documentation."}
