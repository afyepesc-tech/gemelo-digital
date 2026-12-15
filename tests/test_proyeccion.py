"""Pruebas del paso V4b: proyección de la venta a 3 y 6 meses. Datos simulados en memoria."""
import json

import numpy as np
import pandas as pd
import pytest

from ventas import ejemplo_negocio as ej
from ventas.negocio import analizar_archivo, series
from ventas.proyeccion import (RANGO_MINIMO, RANGO_SIN_VALIDAR, _futuro, crecimiento, metodo_a, metodo_c,
                               proyectar)


def tabla(desde, hasta):
    return series(ej.generar(desde=desde, hasta=hasta).assign(tienda="1", festivo=False), "D")


@pytest.fixture(scope="module")
def larga():
    return tabla("2025-01-01", "2026-11-30")      # 23 meses: se puede validar y medir el crecimiento


def test_futuro_cubre_meses_completos():
    f = _futuro(pd.Timestamp("2026-11-30"), "D", 6)
    assert f[0] == pd.Timestamp("2026-12-01") and f[-1] == pd.Timestamp("2027-05-31")
    f = _futuro(pd.Timestamp("2026-11-15"), "D", 6)      # el resto de noviembre más 6 meses completos
    assert f[0] == pd.Timestamp("2026-11-16") and f[-1] == pd.Timestamp("2027-05-31")


def test_metodo_a_alinea_dia_de_la_semana(larga):
    y = larga.sum(axis=1)
    fut = _futuro(y.index[-1], "D", 1)
    a = metodo_a(y, "D", fut)
    assert a[0] == y[fut[0] - pd.Timedelta(days=364)]
    assert pd.Timestamp(fut[0] - pd.Timedelta(days=364)).day_of_week == fut[0].day_of_week


def test_crecimiento_y_tendencia_cerca_del_real(larga):
    y = larga.sum(axis=1)
    assert 0.03 < crecimiento(y, "D") < 0.13          # la simulación crece 8 % al año
    _, tendencia = metodo_c(y, "D", _futuro(y.index[-1], "D", 3))
    assert 0.03 < tendencia < 0.13


def test_proyeccion_con_historia_larga_usa_b_y_c(larga):
    r = proyectar(larga, "D")
    assert r["disponible"] and r["metodo"] == "BC" and r["validado"]
    completos = [m for m in r["meses"] if not m["parcial"]]
    assert len(completos) == 6 and r["total_6"]["meses"] == 6 and r["total_3"]["meses"] == 3
    assert r["total_3"]["proyeccion"] == pytest.approx(sum(m["proyeccion"] for m in completos[:3]))
    assert r["rango_mensual"] >= RANGO_MINIMO
    assert all(m["bajo"] <= m["proyeccion"] <= m["alto"] for m in r["meses"])
    assert sum(c["seis_meses"] for c in r["categorias"]) == pytest.approx(r["total_6"]["proyeccion"], rel=1e-6)
    assert completos[0]["anio_anterior"] is not None
    json.dumps(r, allow_nan=False)


def test_un_anio_de_historia_usa_c_sin_validar():
    r = proyectar(tabla("2025-01-01", "2025-12-31"), "D")
    assert r["disponible"] and r["metodo"] == "C" and not r["validado"]
    assert r["rango_mensual"] == RANGO_SIN_VALIDAR and r["avisos"]


def test_menos_de_un_anio_no_proyecta():
    r = proyectar(tabla("2025-06-01", "2025-12-31"), "D")
    assert not r["disponible"] and "un año" in r["motivo"]


def test_proyeccion_del_primer_semestre_cerca_de_lo_simulado():
    # Con la historia de 2025 se proyecta enero a junio de 2026 y se compara con lo que "vendió" la simulación
    todo = tabla("2025-01-01", "2026-06-30")       # una sola simulación, cortada en dos
    hist = todo[todo.index <= "2025-12-31"]
    real = todo[todo.index >= "2026-01-01"].sum(axis=1).groupby(lambda d: d.month).sum()
    r = proyectar(hist, "D")
    p = np.array([m["proyeccion"] for m in r["meses"] if not m["parcial"]])
    assert np.abs(p - real.to_numpy()).sum() / real.sum() < 0.05


def test_dias_cerrados_se_proyectan_en_cero():
    t = tabla("2025-01-01", "2026-03-31")
    t.loc[t.index.day_of_week == 6] = 0.0          # la tienda no abre los domingos
    r = proyectar(t, "D")
    fut = _futuro(t.index[-1], "D", 6)
    y = t.sum(axis=1)
    c, _ = metodo_c(y, "D", fut)
    assert (c[fut.day_of_week == 6] == 0).all() and (c[fut.day_of_week != 6] > 0).all()
    assert r["disponible"]


def test_fecha_que_cierra_todos_los_anios():
    t = tabla("2024-01-01", "2026-11-30")
    for a in (2024, 2025):
        t.loc[pd.Timestamp(f"{a}-12-25")] = 0.0      # cierra en Navidad
    y = t.sum(axis=1)
    fut = _futuro(y.index[-1], "D", 2)
    c, _ = metodo_c(y, "D", fut)
    assert c[list(fut).index(pd.Timestamp("2026-12-25"))] == 0
    assert c[list(fut).index(pd.Timestamp("2026-12-24"))] > 0


def test_semanal(larga):
    df = ej.generar().assign(tienda="1", festivo=False)
    df = df.assign(fecha=df["fecha"] - pd.to_timedelta(df["fecha"].dt.day_of_week, unit="D"))
    sem = series(df.groupby(["tienda", "categoria", "fecha"], as_index=False)["ventas"].sum(), "W")
    r = proyectar(sem, "W")
    assert r["disponible"] and len([m for m in r["meses"] if not m["parcial"]]) == 6


def test_la_respuesta_de_mi_negocio_trae_la_proyeccion():
    df = ej.generar(desde="2025-01-01", hasta="2026-02-28")
    contenido = df.assign(fecha=df["fecha"].dt.strftime("%d/%m/%Y")).to_csv(sep=";", index=False).encode()
    r = analizar_archivo(contenido)
    assert r["proyeccion"]["disponible"] and r["proyeccion"]["total_6"]["proyeccion"] > 0
    json.dumps(r, allow_nan=False)
