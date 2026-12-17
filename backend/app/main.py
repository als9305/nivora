from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database.mongodb import connect_to_mongo, close_mongo_connection
from app.ml.model_loader import models
from app.routes import health, auth, verification, dashboard, auth_session, integration, integration_gateway, platform_security
from app.utils.logging import logger
from app.utils.security_middleware import ApiSecurityMiddleware

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup tasks
    logger.info("Initializing DeepGuard Backend Service...")
    await connect_to_mongo()
    models.load_all_models()
    yield
    # Shutdown tasks
    await close_mongo_connection()

app = FastAPI(
    title=settings.APP_NAME,
    description="Deepfake-Resilient Adaptive Multi-Modal Authentication Framework API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if settings.ENV.strip().lower() in {"production", "prod"} else "/docs",
    redoc_url=None if settings.ENV.strip().lower() in {"production", "prod"} else "/redoc",
    openapi_url=None if settings.ENV.strip().lower() in {"production", "prod"} else "/openapi.json",
)

# CORS configuration: explicit origins only. Configure CORS_ORIGINS in production.
_cors_origins = [origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Nivora-Client-Id", "X-Nivora-Client-Secret", "X-Nivora-Timestamp"],
)
app.add_middleware(ApiSecurityMiddleware)

# Exception handlers to satisfy Requirement #20 (never crash)
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Global unhandled exception on %s", request.url.path, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error_code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred during security processing.",
        }
    )

from api.routes import deepfake as deepfake_v1
from api.routes import face as face_v1
from api.routes import liveness as liveness_v1
from api.routes import voice as voice_v1
from api.routes import multimodal as multimodal_v1

# Include API Routers
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(auth_session.router)
app.include_router(integration.router)
app.include_router(integration_gateway.router)
app.include_router(platform_security.router)
app.include_router(verification.router)
app.include_router(dashboard.router)
app.include_router(deepfake_v1.router)
app.include_router(face_v1.router)
app.include_router(liveness_v1.router)
app.include_router(voice_v1.router)
app.include_router(multimodal_v1.router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.PORT, reload=settings.DEBUG)
