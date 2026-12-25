from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import create_engine

from .config import Settings
from .errors import install_handlers
from .identity.rate_limit import RateLimiter
from .identity.routes import router


def create_app(settings: Settings) -> FastAPI:
    engine = create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        hide_parameters=True,
        isolation_level="READ COMMITTED",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="DevForum", lifespan=lifespan)
    app.state.engine = engine
    app.state.settings = settings
    app.state.limiter = RateLimiter(settings)
    install_handlers(app)
    app.include_router(router)
    return app
