"""Modelo de scikit-learn para detectar transacciones de blanqueo."""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, f1_score, precision_recall_curve, precision_score, recall_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from .features import CATEGORICAS

SEMILLA = 42
# estos valores salen de comparar varias configuraciones con los datos de validacion
ITERACIONES = 300
APRENDIZAJE = 0.05
MIN_HOJA = 200
REGULARIZACION = 1.0


class ModeloError(Exception):
    """No se ha podido cargar el modelo."""


def crear_modelo(min_hoja: int = MIN_HOJA) -> Pipeline:
    """One hot para las categoricas y un HistGradientBoosting. min_hoja se baja en los tests porque hay pocas filas."""
    preparar = ColumnTransformer(
        [("categoricas", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAS)],
        remainder="passthrough",
    )
    # sin early stopping porque con tan poco blanqueo paraba demasiado pronto
    clasificador = HistGradientBoostingClassifier(
        max_iter=ITERACIONES,
        learning_rate=APRENDIZAJE,
        min_samples_leaf=min_hoja,
        l2_regularization=REGULARIZACION,
        early_stopping=False,
        random_state=SEMILLA,
    )
    return Pipeline([("preparar", preparar), ("clasificador", clasificador)])


def elegir_umbral(y: np.ndarray, probabilidades: np.ndarray) -> float:
    """Busca el umbral que da mejor F1 (se usa con los datos de validacion)."""
    precision, recall, umbrales = precision_recall_curve(y, probabilidades)
    f1 = 2 * precision * recall / np.maximum(precision + recall, 1e-12)
    # el ultimo punto de la curva no tiene umbral
    return float(umbrales[f1[:-1].argmax()])


def evaluar(y: np.ndarray, probabilidades: np.ndarray, umbral: float) -> dict:
    """Métricas para la clase de blanqueo. El accuracy no sirve porque casi todo es 0."""
    pred = (probabilidades >= umbral).astype(int)
    return {
        "precision": round(float(precision_score(y, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
        "pr_auc": round(float(average_precision_score(y, probabilidades)), 4),
        "alertas": int(pred.sum()),
        "blanqueo_real": int(y.sum()),
        "blanqueo_detectado": int((pred & y).sum()),
    }


def guardar_modelo(modelo: Pipeline, umbral: float, historial: dict, path: Path) -> None:
    """Guarda el modelo, el umbral y el historial de las cuentas juntos con joblib."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # comprimido porque el historial tiene muchas cuentas
    joblib.dump({"modelo": modelo, "umbral": umbral, "historial": historial}, path, compress=3)


def cargar_modelo(path: Path) -> dict:
    """Carga lo que guarda guardar_modelo. Lanza ModeloError si no existe o no vale."""
    if not path.exists():
        raise ModeloError(f"No existe el modelo: {path}. Hay que entrenarlo antes con aml.train")
    guardado = joblib.load(path)
    if not isinstance(guardado, dict) or not {"modelo", "umbral", "historial"} <= guardado.keys():
        raise ModeloError(f"El fichero {path} no tiene un modelo valido")
    return guardado


def predecir(guardado: dict, features: pd.DataFrame) -> pd.DataFrame:
    """Devuelve la probabilidad de blanqueo y si salta la alerta para cada transacción."""
    # se redondea antes de comparar con el umbral para que la alerta cuadre con la probabilidad guardada
    probabilidad = guardado["modelo"].predict_proba(features)[:, 1].round(4)
    return pd.DataFrame({
        "probabilidad": probabilidad,
        "alerta": (probabilidad >= guardado["umbral"]).astype(int),
    }, index=features.index)
