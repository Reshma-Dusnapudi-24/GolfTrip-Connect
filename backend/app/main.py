from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core import observability
from app.core.error_handlers import register_exception_handlers

from app.database.session import check_database_connection

from app.modules.ai.service import check_ollama_health

from app.modules.identity.router import router as auth_router
from app.modules.groups.routes import router as group_router
from app.modules.trips.routes import router as trip_router
from app.modules.commerce.routes import router as commerce_router
from app.modules.decisions.routes import router as decision_router
from app.modules.finance.routes import router as finance_router
from app.modules.golf.routes import router as golf_router
from app.modules.memories.routes import router as memories_router
from app.modules.notifications.routes import router as notification_router
from app.modules.operations.routes import router as operations_router
from app.modules.planning.routes import router as planning_router
from app.modules.preferences.routes import router as preference_router
from app.modules.workspace.routes import router as workspace_router


BRAND = "GolfTrip Connect"  # the client-facing name; a local .env may still carry the old one

app = FastAPI(
    title=BRAND,
    version=settings.APP_VERSION,
    description=(
        "GolfTrip Connect platform for collaborative "
        "decision-making, trip planning, financial accountability, "
        "golf competitions and trip memories."
    ),
)


observability.install(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["System"])
def root():

    return {
        "application": BRAND,
        "version": settings.APP_VERSION,
        "status": "running",
    }


@app.get("/api/health", tags=["System"])
def health_check():

    return {
        "status": "healthy",
        "service": "golftrip-connect-backend",
        "version": settings.APP_VERSION,
    }


@app.get("/api/db/health", tags=["System"])
def database_health():

    try:

        check_database_connection()

        return {
            "status": "healthy",
            "database": settings.POSTGRES_DB,
            "connected": True,
        }

    except Exception:

        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "connected": False,
                "message": "Database connection failed",
            },
        )


@app.get("/api/ai/health", tags=["AI"])
async def ai_health():

    result = await check_ollama_health()

    status_code = (
        200
        if result["connected"] and result["model_available"]
        else 503
    )

    return JSONResponse(
        status_code=status_code,
        content=result,
    )


# ==========================================
# API ROUTER REGISTRATION
# ==========================================

app.include_router(auth_router)

app.include_router(
    group_router,
    prefix="/api",
)

app.include_router(
    trip_router,
    prefix="/api",
)

for module_router in (
    commerce_router,
    decision_router,
    finance_router,
    golf_router,
    memories_router,
    operations_router,
    planning_router,
    notification_router,
    preference_router,
    workspace_router,
):
    app.include_router(module_router, prefix="/api")


# ==========================================
# GLOBAL EXCEPTION HANDLERS
# ==========================================

register_exception_handlers(app)
