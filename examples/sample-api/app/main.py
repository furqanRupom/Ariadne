"""Example FastAPI application entry point."""

from fastapi import FastAPI

from app.routes import router

app = FastAPI(title="Sample API")
app.include_router(router)


def serve() -> None:
    import uvicorn

    uvicorn.run("app.main:app")
