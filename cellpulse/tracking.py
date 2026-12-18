"""MLflow tracking, model registry and champion promotion."""

from __future__ import annotations

import os
import pickle
from pathlib import Path

import mlflow
import mlflow.sklearn
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException

from .diagnosis import ModelDiagnoser

DEFAULT_TRACKING_URI = "sqlite:///mlflow.db"
EXPERIMENT = "cellpulse"
MODEL_NAME = "cellpulse-diagnoser"
CHAMPION = "champion"
TRUSTED_TYPES = ["sklearn.tree._tree.Tree"]


def configure(tracking_uri: str | None = None) -> MlflowClient:
    mlflow.set_tracking_uri(tracking_uri or os.getenv("MLFLOW_TRACKING_URI") or DEFAULT_TRACKING_URI)
    mlflow.set_experiment(EXPERIMENT)
    return MlflowClient()


def log_diagnoser(diagnoser: ModelDiagnoser, *, register: bool = True) -> str | None:
    """Log the classifier inside the active run; returns the new registry version."""
    mlflow.log_param("min_confidence", diagnoser.min_confidence)
    info = mlflow.sklearn.log_model(
        diagnoser.model, name="diagnoser", registered_model_name=MODEL_NAME if register else None,
        # The forest's tree nodes are stored as raw indices; we trust files this project wrote.
        skops_trusted_types=TRUSTED_TYPES,
    )
    version = getattr(info, "registered_model_version", None)
    if version is not None:
        MlflowClient().set_model_version_tag(MODEL_NAME, str(version), "min_confidence",
                                             str(diagnoser.min_confidence))
    return None if version is None else str(version)


def load_registered(uri: str) -> ModelDiagnoser:
    """Load `models:/cellpulse-diagnoser@champion` or `models:/cellpulse-diagnoser/3`."""
    model = mlflow.sklearn.load_model(uri)
    min_conf = 0.7
    client = MlflowClient()
    try:
        name, ref = uri.removeprefix("models:/").replace("@", "/").split("/", 1)
        mv = (client.get_model_version_by_alias(name, ref) if not ref.isdigit()
              else client.get_model_version(name, ref))
        min_conf = float(mv.tags.get("min_confidence", min_conf))
    except (MlflowException, ValueError):
        pass
    return ModelDiagnoser(model, list(model.classes_), min_confidence=min_conf)


def champion_version(client: MlflowClient) -> str | None:
    try:
        return client.get_model_version_by_alias(MODEL_NAME, CHAMPION).version
    except MlflowException:
        return None


def save_local(obj, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        pickle.dump(obj, fh)
    return path


def load_local(path: Path):
    with Path(path).open("rb") as fh:
        return pickle.load(fh)  # noqa: S301 - only files this project wrote
