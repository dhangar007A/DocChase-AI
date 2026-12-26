from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, engine
from app.routes import auth, clients, export, intake, review, webhooks


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.ENV == "development" and settings.DATABASE_URL.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="DocChase AI API",
        version="1.0.0",
        description="B2B GST invoice collection, extraction, validation, and export platform for Indian CA firms.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(clients.router)
    app.include_router(intake.router)
    app.include_router(review.router)
    app.include_router(export.router)
    app.include_router(webhooks.router)

    @app.get("/", tags=["health"])
    def root():
        return {
            "service": "DocChase AI API",
            "version": "1.0.0",
            "status": "ok",
            "health": "/health",
            "docs": "/docs",
        }

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return Response(status_code=204)

    @app.get("/health", tags=["health"])
    def health_check():
        return {"status": "ok", "env": settings.ENV, "mock_extraction": settings.MOCK_EXTRACTION}

    return app


app = create_app()
