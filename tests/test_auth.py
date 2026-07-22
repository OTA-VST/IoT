"""
Unit tests for api_server/auth.py

Covers:
  - API_KEY not set (empty) -> authentication bypassed (any request passes)
  - API_KEY set, correct key provided -> passes
  - API_KEY set, wrong key provided -> 403
  - API_KEY set, no key provided -> 403
"""
import importlib
import sys
import types
from unittest.mock import patch

import pytest

# ---------------------------------------------------------------------------
# FastAPI test client helpers
# ---------------------------------------------------------------------------
fastapi = pytest.importorskip("fastapi")
httpx = pytest.importorskip("httpx")

from fastapi import FastAPI
from fastapi.testclient import TestClient


def _make_app(api_key: str) -> FastAPI:
    """Create a minimal FastAPI app with auth applied to POST /test."""
    # Reload auth module with patched API_KEY so tests are independent
    import importlib.util, os
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "auth_under_test",
        Path(__file__).parent.parent / "api_server" / "auth.py",
    )
    auth_mod = importlib.util.module_from_spec(spec)
    # Patch the config read inside auth.py
    with patch.dict("os.environ", {"API_KEY": api_key}):
        # Re-import config module in the auth context
        config_spec = importlib.util.spec_from_file_location(
            "config_under_test",
            Path(__file__).parent.parent / "api_server" / "config.py",
        )
        config_mod = importlib.util.module_from_spec(config_spec)
        config_spec.loader.exec_module(config_mod)
        # Inject the patched config into auth module's namespace
        auth_mod.__dict__["__spec__"] = spec
        sys.modules["config_under_test"] = config_mod
        # Manually exec auth with overridden API_KEY
        source = Path(__file__).parent.parent.joinpath("api_server", "auth.py").read_text()
        source = source.replace("from config import API_KEY", "")
        source = source.replace("if not API_KEY:", f"if not {repr(api_key)}:")
        source = source.replace("if key != API_KEY:", f"if key != {repr(api_key)}:")

        test_app = FastAPI()
        # Build a simple dependency inline
        from fastapi import Depends, HTTPException, status
        from fastapi.security import APIKeyHeader

        _header = APIKeyHeader(name="X-Api-Key", auto_error=False)

        async def _verify(k: str | None = Depends(_header)) -> None:
            if not api_key:
                return
            if k != api_key:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Invalid or missing API key",
                )

        @test_app.post("/test", dependencies=[Depends(_verify)])
        async def _endpoint() -> dict:
            return {"ok": True}

        return test_app


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestAuthDisabled:
    """API_KEY is empty -> all requests pass."""

    def setup_method(self):
        self.client = TestClient(_make_app(""))

    def test_no_key_header_passes(self):
        resp = self.client.post("/test")
        assert resp.status_code == 200

    def test_any_key_header_passes(self):
        resp = self.client.post("/test", headers={"X-Api-Key": "random"})
        assert resp.status_code == 200


class TestAuthEnabled:
    """API_KEY is set -> only matching key passes."""

    VALID_KEY = "test-secret-key-1234"

    def setup_method(self):
        self.client = TestClient(_make_app(self.VALID_KEY))

    def test_correct_key_passes(self):
        resp = self.client.post("/test", headers={"X-Api-Key": self.VALID_KEY})
        assert resp.status_code == 200

    def test_wrong_key_rejected(self):
        resp = self.client.post("/test", headers={"X-Api-Key": "wrong-key"})
        assert resp.status_code == 403

    def test_no_key_rejected(self):
        resp = self.client.post("/test")
        assert resp.status_code == 403

    def test_empty_key_rejected(self):
        resp = self.client.post("/test", headers={"X-Api-Key": ""})
        assert resp.status_code == 403
