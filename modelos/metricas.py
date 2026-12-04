"""Metricas de evaluacion comunes a todos los modelos.

Dos niveles:
  - Por MINUTO: precision, recall, F1, PR-AUC, ROC-AUC (lo clasico en mineria de datos).
  - Por EVENTO (lo que le importa a SRE): de las fallas, cuantas se detectaron (recall de incidentes),
    cuanto se tardo la primera alerta (MTTD) y cuantas falsas alarmas hubo por dia.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, f1_score, precision_recall_curve, precision_score,
                             recall_score, roc_auc_score)


def metricas_minuto(y, score, umbral):
    pred = (score >= umbral).astype(int)
    return {
        "pr_auc": average_precision_score(y, score),
        "roc_auc": roc_auc_score(y, score),
        "precision": precision_score(y, pred, zero_division=0),
        "recall": recall_score(y, pred, zero_division=0),
        "f1": f1_score(y, pred, zero_division=0),
    }


def elegir_umbral(y, score, recall_minimo=None):
    """Umbral que maximiza F1. Si se da recall_minimo, el de mejor precision que lo cumpla."""
    p, r, u = precision_recall_curve(y, score)
    p, r = p[:-1], r[:-1]
    if recall_minimo is not None and (r >= recall_minimo).any():
        ok = r >= recall_minimo
        return float(u[ok][np.argmax(p[ok])])
    f1 = 2 * p * r / np.clip(p + r, 1e-12, None)
    return float(u[np.argmax(f1)])


# Los detectores de anomalias (LOF, Isolation Forest) se validaron en el notebook 06 exigiendo 2 minutos
# seguidos sobre el umbral. Con 1 solo minuto, LOF pasa de 0,29 a ~9 falsas alarmas por dia en prueba.
# Esta constante es la unica fuente de esa regla: la usan el registro, la API y el analisis de sesgos.
SEGUIDAS_ANOMALIA = 2


def alertas(df, activa, seguidas=1):
    """Una alerta se dispara cuando la condicion se cumple `seguidas` minutos consecutivos."""
    s = pd.Series(np.asarray(activa, dtype=bool), index=df.index)
    racha = s.groupby([df["id_simulacion"], (~s).cumsum()]).cumsum()
    return (racha >= seguidas).to_numpy()


def metricas_evento(df, alerta, ventana_previa=5):
    """df: id_simulacion, minuto, incidente_actual, incidente_5min, id_falla. alerta: arreglo booleano por fila.

    - Una falla cuenta como detectada si hay alerta entre `ventana_previa` minutos antes de su inicio y su fin.
    - MTTD = minutos desde el inicio hasta la primera alerta (+1 porque la ventana se evalua al cerrar el minuto).
      Si la alerta llega antes del inicio, el valor es 0 o negativo: el incidente se anticipo.
    - Falsa alarma = alerta que empieza en un minuto sin incidente y que tampoco es previo a uno.
    """
    d = df[["id_simulacion", "minuto", "incidente_actual", "incidente_5min", "id_falla"]].copy()
    d["alerta"] = np.asarray(alerta, dtype=bool)
    dias = len(d) / 1440

    detectadas, anticipadas, tiempos = 0, 0, []
    for (esc, _), z in d[d["id_falla"] > 0].groupby(["id_simulacion", "id_falla"]):
        ini, fin = z["minuto"].min(), z["minuto"].max()
        w = d[(d["id_simulacion"] == esc) & d["minuto"].between(ini - ventana_previa, fin) & d["alerta"]]
        if len(w):
            detectadas += 1
            t = w["minuto"].min() - ini + 1
            anticipadas += int(t <= 0)
            tiempos.append(t)
    n_fallas = d[d["id_falla"] > 0].groupby(["id_simulacion", "id_falla"]).ngroups

    inicio = d["alerta"] & ~d.groupby("id_simulacion")["alerta"].shift(1, fill_value=False)
    falsas = int((inicio & (d["incidente_actual"] == 0) & (d["incidente_5min"] == 0)).sum())
    return {
        "fallas": n_fallas,
        "recall_incidentes": detectadas / n_fallas if n_fallas else np.nan,
        "anticipadas": anticipadas,
        "mttd_min": float(np.mean(tiempos)) if tiempos else np.nan,
        "falsas_alarmas_dia": falsas / dias,
    }


def alerta_umbral_fijo(df, p95=800, error=0.02, seguidas=2):
    """Linea base definida en la comprension del negocio."""
    supera = (df["latencia_p95"] > p95) | (df["tasa_error"] > error)
    return alertas(df, supera, seguidas)
