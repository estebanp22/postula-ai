from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import applications, auth, companies, cv, jobs, profile, tailor


def create_app() -> FastAPI:
    app = FastAPI(title="Postula AI", version="0.1.0")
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
