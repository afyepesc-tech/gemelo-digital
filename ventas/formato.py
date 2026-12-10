"""Formato minimo de ventas: el contrato de datos del modulo Ventas.

La idea es que el modulo no dependa de las columnas de un dataset en particular. Cualquier fuente
(el dataset de Kaggle, el Excel de una tienda de barrio o la exportacion de un sistema de caja) se
convierte primero a esta tabla y de ahi en adelante todo (lake, API, portal, modelos) es igual.

Columnas obligatorias:
    fecha       fecha de la venta o inicio del periodo (dia o semana)
    categoria   categoria, departamento o producto (texto)
    ventas      valor vendido en ese periodo (puede ser negativo si hubo devoluciones)
Columnas opcionales:
    tienda      punto de venta (si el negocio tiene uno solo, se llena con "1")
    cantidad    unidades vendidas
    festivo     si el periodo tiene un dia festivo (True/False)
"""
import pandas as pd

OBLIGATORIAS = ("fecha", "categoria", "ventas")
OPCIONALES = ("tienda", "cantidad", "festivo")


class FormatoInvalido(ValueError):
    pass


def validar(df):
    """Revisa que la tabla cumpla el formato minimo y la deja con los tipos correctos."""
    faltan = [c for c in OBLIGATORIAS if c not in df.columns]
    if faltan:
        raise FormatoInvalido(f"Faltan columnas obligatorias: {', '.join(faltan)}")
    out = df[[c for c in OBLIGATORIAS + OPCIONALES if c in df.columns]].copy()
    out["fecha"] = pd.to_datetime(out["fecha"], errors="coerce")
    out["ventas"] = pd.to_numeric(out["ventas"], errors="coerce").astype(float)
    malas = int(out["fecha"].isna().sum() + out["ventas"].isna().sum())
    if malas:
        raise FormatoInvalido(f"{malas} valores de fecha o ventas no se pudieron leer")
    out["categoria"] = out["categoria"].astype(str).str.strip()
    out["tienda"] = out["tienda"].astype(str).str.strip() if "tienda" in out else "1"
    out["festivo"] = out["festivo"].astype(bool) if "festivo" in out else False
    if "cantidad" in out:
        out["cantidad"] = pd.to_numeric(out["cantidad"], errors="coerce")
    duplicadas = int(out.duplicated(["tienda", "categoria", "fecha"]).sum())
    if duplicadas:
        raise FormatoInvalido(f"{duplicadas} filas repiten tienda, categoria y fecha")
    return out.sort_values(["tienda", "categoria", "fecha"]).reset_index(drop=True)
