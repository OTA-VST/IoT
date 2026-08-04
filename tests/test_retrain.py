"""
Unit tests for api_server/retrain_monitor.py

Covers:
  - run_monitor exits immediately when RETRAIN_WEBHOOK_URL is empty
  - run_monitor POSTs webhook when count >= threshold
  - run_monitor does NOT re-trigger if count hasn't grown since last trigger
  - trigger_now calls webhook and updates state
  - webhook failure does not raise / does not update last_triggered_count
"""
import asyncio
import importlib
import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Load retrain_monitor with overridable config
# ---------------------------------------------------------------------------

RETRAIN_MOD_PATH = Path(__file__).parent.parent / "api_server" / "retrain_monitor.py"


def _load_monitor(webhook_url: str = "", threshold: int = 5, interval: int = 0):
    """Load a fresh copy of retrain_monitor with patched config values."""
    spec = importlib.util.spec_from_file_location("retrain_monitor_t", RETRAIN_MOD_PATH)
    mod = importlib.util.module_from_spec(spec)

    # Patch config constants before exec
    config_stub = types.ModuleType("config")
    config_stub.RETRAIN_WEBHOOK_URL = webhook_url
    config_stub.RETRAIN_TRIGGER_THRESHOLD = threshold
    config_stub.RETRAIN_CHECK_INTERVAL_S = interval
    sys.modules["config"] = config_stub

    # Always stub sqlalchemy so that real SQLAlchemy (installed for api_server)
    # does not interfere when select/func are used with MagicMock tables.
    _orig_sqlalchemy = sys.modules.get("sqlalchemy")
    sa_stub = types.ModuleType("sqlalchemy")
    sa_stub.func = MagicMock()
    sa_stub.select = MagicMock()
    sys.modules["sqlalchemy"] = sa_stub

    # database stub (circular import guard inside monitor)
    db_stub = types.ModuleType("database")
    db_stub.InspectionResult = MagicMock()
    sys.modules["database"] = db_stub

    spec.loader.exec_module(mod)

    # Restore real sqlalchemy after module load (references bound to stubs are kept)
    if _orig_sqlalchemy is not None:
        sys.modules["sqlalchemy"] = _orig_sqlalchemy
    else:
        sys.modules.pop("sqlalchemy", None)

    # Reset in-memory state
    mod._state.update({
        "last_triggered_at": None,
        "last_triggered_count": 0,
        "last_checked_at": None,
        "last_checked_count": 0,
        "total_triggers": 0,
    })
    return mod


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_session_factory(count: int):
    """Return an async session factory stub returning count for COUNT query."""
    mock_result = MagicMock()
    mock_result.scalar_one.return_value = count

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    factory = MagicMock(return_value=mock_session)
    return factory


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestRunMonitorDisabled:
    def test_exits_immediately_when_no_webhook_url(self):
        """run_monitor should return immediately when RETRAIN_WEBHOOK_URL is empty."""
        mod = _load_monitor(webhook_url="", threshold=5, interval=0)
        factory = _make_session_factory(count=99)

        asyncio.run(mod.run_monitor(factory))
        # If we reach here without hanging, the guard worked
        assert mod._state["total_triggers"] == 0


class TestRunMonitorEnabled:
    def test_fires_webhook_when_count_exceeds_threshold(self):
        """Webhook is called when needs_review count >= threshold."""
        mod = _load_monitor(webhook_url="http://ci/retrain", threshold=5, interval=0)
        factory = _make_session_factory(count=10)

        # First sleep returns normally (loop body runs), second raises CancelledError (loop stops)
        sleep_effects = [None, asyncio.CancelledError()]

        with patch.object(mod, "_send_webhook", return_value=True) as mock_wh:
            with patch("asyncio.sleep", new_callable=AsyncMock, side_effect=sleep_effects):
                asyncio.run(mod.run_monitor(factory))

        mock_wh.assert_called_once_with(10)
        assert mod._state["total_triggers"] == 1
        assert mod._state["last_triggered_count"] == 10

    def test_does_not_retrigger_if_count_unchanged(self):
        """No second webhook if count has not grown since last trigger."""
        mod = _load_monitor(webhook_url="http://ci/retrain", threshold=5, interval=0)
        # Simulate count already triggered at 10
        mod._state["last_triggered_count"] = 10
        factory = _make_session_factory(count=10)

        sleep_effects = [None, asyncio.CancelledError()]

        with patch.object(mod, "_send_webhook", return_value=True) as mock_wh:
            with patch("asyncio.sleep", new_callable=AsyncMock, side_effect=sleep_effects):
                asyncio.run(mod.run_monitor(factory))

        mock_wh.assert_not_called()
        assert mod._state["total_triggers"] == 0

    def test_webhook_failure_does_not_update_state(self):
        """If webhook POST fails, last_triggered_count must not be updated."""
        mod = _load_monitor(webhook_url="http://ci/retrain", threshold=5, interval=0)
        factory = _make_session_factory(count=20)

        sleep_effects = [None, asyncio.CancelledError()]

        with patch.object(mod, "_send_webhook", return_value=False):
            with patch("asyncio.sleep", new_callable=AsyncMock, side_effect=sleep_effects):
                asyncio.run(mod.run_monitor(factory))

        assert mod._state["total_triggers"] == 0
        assert mod._state["last_triggered_count"] == 0


class TestTriggerNow:
    def test_trigger_now_calls_webhook_and_updates_state(self):
        mod = _load_monitor(webhook_url="http://ci/retrain", threshold=5, interval=0)
        factory = _make_session_factory(count=30)

        with patch.object(mod, "_send_webhook", return_value=True) as mock_wh:
            result = asyncio.run(mod.trigger_now(factory))

        mock_wh.assert_called_once_with(30)
        assert result["triggered"] is True
        assert result["needs_review_count"] == 30
        assert mod._state["total_triggers"] == 1

    def test_trigger_now_no_webhook_url(self):
        mod = _load_monitor(webhook_url="", threshold=5, interval=0)
        factory = _make_session_factory(count=30)

        with patch.object(mod, "_send_webhook") as mock_wh:
            result = asyncio.run(mod.trigger_now(factory))

        mock_wh.assert_not_called()
        assert result["triggered"] is False
        assert result["webhook_url"] is None
