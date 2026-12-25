"""Example FastAPI application entry point."""

from app.routes import router
from fastapi import FastAPI

app = FastAPI(title="Sample API")
app.include_router(router)


def serve() -> None:
    import uvicorn

    uvicorn.run("app.main:app")
