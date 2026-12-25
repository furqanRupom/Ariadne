"""Example HTTP routes."""

from app.services import greet
from fastapi import APIRouter

router = APIRouter()


@router.get("/hello/{name}")
def hello(name: str) -> dict[str, str]:
    return {"message": greet(name)}
