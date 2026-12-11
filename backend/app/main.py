from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import applications, auth, companies, cv, jobs, profile, tailor
from app.services import scheduler


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    auto = scheduler.from_settings()
    auto.start()
    try:
        yield
    finally:
        auto.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="Postula AI", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for module in (auth, profile, cv, tailor, companies, jobs, applications):
        app.include_router(module.router)

    @app.get("/api/health", tags=["sistema"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
