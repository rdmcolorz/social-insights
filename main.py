import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

import database
import models
from routers import briefs, collections, dashboard, insights
from scheduler import start_scheduler, stop_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    models.Base.metadata.create_all(bind=database.engine)
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(title="Social Insights", lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(dashboard.router)
app.include_router(collections.router, prefix="/api")
app.include_router(insights.router, prefix="/api")
app.include_router(briefs.router, prefix="/api")
