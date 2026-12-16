"""Pruebas del paso V2b: árbol de decisión de Ventas (reglas legibles y su lugar en la API)."""
import numpy as np
import pandas as pd
import pytest
from sklearn.tree import DecisionTreeRegressor

from api.ventas_datos import DatosVentas
from ventas.arbol import NOMBRES, reglas, texto_condicion
from ventas.pronostico import VARIABLES


def test_reglas_de_un_arbol_pequeno():
    rng = np.random.default_rng(0)
    x = pd.DataFrame({"media4": rng.uniform(0, 100, 400), "festivo": rng.integers(0, 2, 400)})
    y = np.where(x["media4"] > 50, 1000.0, 200.0) + np.where(x["festivo"] == 1, 300.0, 0.0)
    m = DecisionTreeRegressor(max_depth=2, random_state=0).fit(x, y)
    rg = reglas(m, list(x.columns))
    assert len(rg) == 4
    assert sum(r["parte_de_las_filas"] for r in rg) == pytest.approx(1.0)
    alta = max(rg, key=lambda r: r["venta_pronosticada"])
    assert alta["venta_pronosticada"] == pytest.approx(1300, rel=0.01)
    textos = [texto_condicion(c) for c in alta["condiciones"]]
    assert any(t.startswith("promedio de las últimas 4 semanas >") for t in textos)
    assert "es semana con festivo" in textos


def test_todas_las_variables_tienen_nombre_en_espanol():
    assert set(VARIABLES) <= set(NOMBRES)


def test_la_api_muestra_el_arbol_cuando_existe():
    f = pd.to_datetime(["2012-02-03", "2012-02-10"])
    ventas = pd.DataFrame({"tienda": 1, "categoria": "Depto 01", "fecha": f, "ventas": [100.0, 110.0], "festivo": False})
    tiendas = pd.DataFrame({"tienda": [1], "tipo": ["A"], "tamano": [150000]})
    val = pd.DataFrame({"tienda": 1, "categoria": "Depto 01", "corte": "Corte X", "fecha": f, "relleno": False,
                        "festivo": [0, 1], "temporada_alta": False, "real": [100.0, 110.0]})
    val = val.assign(combinado=val["real"], modelo=val["real"], ingenuo=val["real"] + 10, estacional=val["real"] + 20,
                     media4=val["real"] + 30, arbol=val["real"] + 5)
    sig = pd.DataFrame({"tienda": [1], "categoria": ["Depto 01"], "fecha": pd.to_datetime(["2012-02-17"]), "pronostico": [105.0],
                        "fuente": ["modelo"], "modelo": [105.0], "ingenuo": [110.0], "estacional": [90.0], "media4": [100.0], "festivo": [0]})
    arbol = {"cortes": [], "promedio_cortes": {}, "modelo_final": {"profundidad": 3}, "reglas_profundidad_3": [], "importancia": {}}
    p = DatosVentas(ventas, tiendas, {}, val, sig, {"version": "1.0.0"}, arbol=arbol).pronostico()
    assert p["arbol"] == arbol
    w = p["cortes"][0]["wmae"]
    assert w["arbol"] == pytest.approx(5.0) and w["combinado"] == 0


def test_sin_columna_del_arbol_no_aparece():
    f = pd.to_datetime(["2012-02-03"])
    ventas = pd.DataFrame({"tienda": 1, "categoria": "Depto 01", "fecha": f, "ventas": [100.0], "festivo": False})
    tiendas = pd.DataFrame({"tienda": [1], "tipo": ["A"], "tamano": [150000]})
    val = pd.DataFrame({"tienda": 1, "categoria": "Depto 01", "corte": "Corte X", "fecha": f, "relleno": False, "festivo": [0],
                        "temporada_alta": False, "real": [100.0], "combinado": [100.0], "modelo": [100.0], "ingenuo": [90.0],
                        "estacional": [80.0], "media4": [95.0]})
    sig = pd.DataFrame({"tienda": [1], "categoria": ["Depto 01"], "fecha": pd.to_datetime(["2012-02-10"]), "pronostico": [100.0],
                        "fuente": ["modelo"], "modelo": [100.0], "ingenuo": [100.0], "estacional": [90.0], "media4": [100.0], "festivo": [0]})
    p = DatosVentas(ventas, tiendas, {}, val, sig, None).pronostico()
    assert "arbol" not in p["cortes"][0]["wmae"] and p["arbol"] is None
