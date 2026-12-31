from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import create_engine

from .community.adoption import router as adoption_router
from .community.discussion import router as discussion_router
from .community.management import router as management_router
from .community.publication import router as publication_router
from .config import Settings
from .curation import VoteHooks
from .curation import router as curation_router
from .drafts.routes import router as drafts_router
from .errors import install_handlers
from .features import router as feature_router
from .governance import router as governance_router
from .harvest.routes import router as harvest_router
from .identity.rate_limit import RateLimiter
from .identity.routes import router as identity_router
from .inbox import router as inbox_router
from .intake import DedupPolicy
from .intake.routes import router as intake_router
from .reading.routes import router as reading_router


def create_app(
    settings: Settings,
    *,
    intake_policy: DedupPolicy | None = None,
    vote_hooks: VoteHooks | None = None,
) -> FastAPI:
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
    app.state.vote_hooks = vote_hooks or VoteHooks()
    app.state.intake_policy = intake_policy
    install_handlers(app)
    app.include_router(identity_router)
    app.include_router(governance_router)
    app.include_router(inbox_router)
    app.include_router(curation_router)
    app.include_router(feature_router)
    app.include_router(drafts_router)
    app.include_router(publication_router)
    app.include_router(management_router)
    app.include_router(discussion_router)
    app.include_router(adoption_router)
    app.include_router(reading_router)
    app.include_router(intake_router)
    app.include_router(harvest_router)
    return app
