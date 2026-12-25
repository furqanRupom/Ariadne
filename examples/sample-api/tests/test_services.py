"""Tests for the sample API."""

from app.services import greet


def test_greet() -> None:
    assert greet("Ariadne") == "Hello, Ariadne!"
