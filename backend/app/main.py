"""Archangel application entry point."""

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
)

app.include_router(api_router, prefix="/api/v1")

"""Archangel application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from app.database.session import SessionLocal
from app.services.endpoint_monitor import mark_stale_endpoints_offline


logger = logging.getLogger(__name__)


async def offline_monitor():
    """Check for endpoints that have stopped sending heartbeats."""
    while True:
        try:
            with SessionLocal() as db:
                count = await asyncio.to_thread(
                    mark_stale_endpoints_offline, db
                )

            if count > 0:
                logger.info(
                    "Marked %s endpoint(s) offline", count
                )

        except Exception:
            logger.exception("Endpoint monitoring failed")

        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(offline_monitor())

    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.include_router(api_router, prefix="/api/v1")
