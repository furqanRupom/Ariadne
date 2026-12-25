"""Example HTTP routes."""

from fastapi import APIRouter

from app.services import greet

router = APIRouter()


@router.get("/hello/{name}")
def hello(name: str) -> dict[str, str]:
    return {"message": greet(name)}
