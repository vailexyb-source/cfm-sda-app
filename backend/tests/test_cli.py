"""The openapi command feeds the frontend's generated client (frontend/openapi.json)."""

import json

import pytest

from app.cli import main


def test_openapi_prints_the_schema(capsysbinary: pytest.CaptureFixture[bytes]) -> None:
    assert main(["openapi"]) == 0
    out = capsysbinary.readouterr().out
    assert b"\r\n" not in out  # same bytes on Windows and Linux: CI compares the file
    schema = json.loads(out)
    assert "/api/v1/auth/login" in schema["paths"]
    assert "TokenResponse" in schema["components"]["schemas"]
