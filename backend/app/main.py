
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


def check_offline_endpoints():
    """Check endpoint status using a dedicated database session."""
    with SessionLocal() as db:
        return mark_stale_endpoints_offline(db)


async def offline_monitor():
    """Continuously check for endpoints that stopped sending heartbeats."""
    while True:
        try:
            count = await asyncio.to_thread(check_offline_endpoints)

            if count > 0:
                logger.info(
                    "Marked %s endpoint(s) offline",
                    count,
                )

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception("Endpoint monitoring failed")

        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage background monitoring during application lifecycle."""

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
