from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.core.config import settings
from backend.core.database import init_db, close_db
from backend.core.logging import CorrelationIdMiddleware, get_logger
from backend.schemas.common import ErrorResponse

# API Routers
import os
from fastapi.staticfiles import StaticFiles
from backend.api.auth import router as auth_router
from backend.api.profile import router as profile_router
from backend.api.resumes import router as resumes_router
from backend.api.jobs import router as jobs_router
from backend.api.applications import router as applications_router
from backend.api.tailor import router as tailor_router
from backend.api.interview import router as interview_router
from backend.api.chat import router as chat_router
from backend.api.preferences import router as preferences_router

logger = get_logger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting up application...")
    await init_db()
    yield
    # Shutdown
    logger.info("Shutting down application...")
    await close_db()

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json"
)

# Middlewares
app.add_middleware(CorrelationIdMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def private_responses(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

# Exception Handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            success=False,
            error="Internal Server Error",
            detail=str(exc) if settings.DEBUG else None
        ).model_dump()
    )

# Routers
app.include_router(auth_router, prefix="/api/auth", tags=["Auth"])
app.include_router(profile_router, prefix="/api/profile", tags=["Profile"])
app.include_router(resumes_router, prefix="/api/resumes", tags=["Resumes"])
app.include_router(jobs_router, prefix="/api/jobs", tags=["Jobs"])
app.include_router(applications_router, prefix="/api/applications", tags=["Applications"])
app.include_router(tailor_router, prefix="/api/tailor", tags=["Resume Tailor"])
app.include_router(interview_router, prefix="/api/interview", tags=["Interview Prep"])
app.include_router(chat_router, prefix="/api/chat", tags=["AI Chat"])
app.include_router(preferences_router, prefix="/api/preferences", tags=["Preferences"])

# Mount static storage for screenshots & resumes
os.makedirs("storage", exist_ok=True)


@app.get("/api/health", tags=["Health"])
async def health_check():
    from backend.core.database import get_database
    db = get_database()
    if not settings.DEMO_MODE:
        await db.command("ping")
    report = await db.discovery.find_one({"_id": "latest"}, {"state": 1, "completed_at": 1})
    return {"status": "ok", "storage": "demo" if settings.DEMO_MODE else "mongo",
            "discovery": report.get("state") if report else "never",
            "last_import": report.get("completed_at") if report else None}
