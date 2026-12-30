"""Точка входу FastAPI-застосунку."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ORIGINS
from app.errors import register_error_handlers
from app.routers import (
    auth,
    bookings,
    catalog,
    expenses,
    external,
    guide,
    health,
    live,
    moderation,
    photos,
    planning,
    reports,
    trip_tours,
    trips,
)

app = FastAPI(title="Travel Planner API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_error_handlers(app)

for module in (
    health,
    auth,
    catalog,
    trips,
    expenses,
    planning,
    external,
    live,
    guide,
    moderation,
    photos,
    trip_tours,
    reports,
    bookings,
):
    app.include_router(module.router, prefix="/api")
