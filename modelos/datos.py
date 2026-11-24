"""Carga de los conjuntos de modelado y de la particion (comun a todos los notebooks de modelos)."""
import json
import os

import pandas as pd


def raiz():
    d = os.getcwd()
    return os.path.dirname(d) if os.path.basename(d) in ("analisis", "modelos") else d


FORMATO = os.getenv("LAKE_FORMATO", "parquet")


def cargar(conjunto):
    r = os.path.join(raiz(), "datos", "lake", "oro", "modelado", f"{conjunto}.{FORMATO}")
    df = pd.read_parquet(r) if FORMATO == "parquet" else pd.read_csv(r)
    return df.sort_values(["id_simulacion", "minuto"]).reset_index(drop=True)


def particion():
    with open(os.path.join(raiz(), "modelos", "artefactos", "particion.json"), encoding="utf-8") as fh:
        return json.load(fh)


def ruta_artefacto(nombre):
    d = os.path.join(raiz(), "modelos", "artefactos")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, nombre)


def ruta_evidencia(nombre):
    d = os.path.join(raiz(), "docs", "evidencias")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, nombre)
