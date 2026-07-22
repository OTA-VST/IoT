"""
MLflow integration for train_sample.py.

Usage:
    MLflow tracking is automatically enabled when MLFLOW_TRACKING_URI is set.
    Run standalone MLflow server:
        docker compose --profile mlflow up -d mlflow
    Then set in .env:
        MLFLOW_TRACKING_URI=http://localhost:5000

Provides:
    log_run()  – wrap a training epoch with MLflow auto-logging
"""

import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", "")
MLFLOW_EXPERIMENT_NAME = os.getenv("MLFLOW_EXPERIMENT_NAME", "iot-inspection")


def is_enabled() -> bool:
    return bool(MLFLOW_TRACKING_URI)


def start_run(params: dict[str, Any]):
    """
    Start an MLflow run and log hyperparameters.
    Returns (run_id, mlflow) or (None, None) if MLflow is not configured.
    """
    if not is_enabled():
        logger.info("MLFLOW_TRACKING_URI not set - MLflow logging disabled")
        return None, None
    try:
        import mlflow

        mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
        mlflow.set_experiment(MLFLOW_EXPERIMENT_NAME)
        run = mlflow.start_run()
        mlflow.log_params(params)
        logger.info("MLflow run started: %s (%s)", run.info.run_id, MLFLOW_TRACKING_URI)
        return run.info.run_id, mlflow
    except ImportError:
        logger.warning("mlflow package not installed - skipping MLflow logging")
        return None, None
    except Exception as exc:
        logger.warning("MLflow start_run failed: %s", exc)
        return None, None


def log_epoch(mlflow_obj, epoch: int, metrics: dict[str, float]) -> None:
    """Log per-epoch metrics. No-op if mlflow_obj is None."""
    if mlflow_obj is None:
        return
    try:
        mlflow_obj.log_metrics(metrics, step=epoch)
    except Exception as exc:
        logger.warning("MLflow log_epoch failed: %s", exc)


def log_model(mlflow_obj, model_path: str, metadata: dict[str, Any]) -> None:
    """Log the best model artifact and summary metrics."""
    if mlflow_obj is None:
        return
    try:
        path = Path(model_path)
        mlflow_obj.log_artifact(str(path))
        meta_path = path.with_suffix(".json")
        if meta_path.exists():
            mlflow_obj.log_artifact(str(meta_path))
        mlflow_obj.log_metrics({k: v for k, v in metadata.items() if isinstance(v, (int, float))})
        logger.info("MLflow: logged model artifact %s", path.name)
    except Exception as exc:
        logger.warning("MLflow log_model failed: %s", exc)


def end_run(mlflow_obj) -> None:
    """End the active MLflow run."""
    if mlflow_obj is None:
        return
    try:
        mlflow_obj.end_run()
    except Exception:
        pass
