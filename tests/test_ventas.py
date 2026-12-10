"""Pruebas del modulo Ventas: formato minimo, limpieza del ELT y rutas de la API.

Usan tablas pequenas armadas en memoria; no necesitan los CSV ni los modelos:
    python -m pytest tests/test_ventas.py -v
"""
import secrets

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.almacen import AlmacenMemoria, ahora
from api.config import Config
from api.seguridad import hashear
from api.ventas_datos import DatosVentas
from ventas.etl import limpiar
from ventas.formato import FormatoInvalido, validar
from ventas import anomalias as A, pronostico as P
from ventas.calendario import evento_cercano, pascua
from ventas.segmentacion import abc_xyz


class ServicioVacio:
    version = {}


def semanas(*fechas):
    return pd.to_datetime(list(fechas))


@pytest.fixture(scope="module")
def cliente():
    from api.aplicacion import crear_app
    f = semanas("2011-02-04", "2011-02-11", "2012-02-03", "2012-02-10")
    filas = []
    for tienda, factor in ((1, 1.0), (2, 0.5)):
        for cat, base in (("Depto 01", 100.0), ("Depto 02", 10.0)):
            for k, fecha in enumerate(f):
                filas.append({"tienda": tienda, "categoria": cat, "fecha": fecha, "festivo": k % 2 == 1,
                              "ventas": base * factor * (2 if k % 2 else 1) * (1.1 if fecha.year == 2012 else 1)})
    ventas = pd.DataFrame(filas)
    tiendas = pd.DataFrame({"tienda": [1, 2], "tipo": ["A", "B"], "tamano": [150000, 40000]})
    # Validacion del pronostico: 2 semanas de un corte, 2 series; el modelo acierta y el ingenuo se equivoca en 10
    val = pd.DataFrame({"tienda": [1, 1, 2, 2], "categoria": ["Depto 01"] * 4, "corte": ["Corte X"] * 4,
                        "fecha": pd.to_datetime(["2012-02-03", "2012-02-10"] * 2), "relleno": [False, False, False, True],
                        "festivo": [0, 1, 0, 1], "temporada_alta": [False] * 4, "real": [100.0, 200.0, 50.0, 0.0]})
    val = val.assign(combinado=val["real"], modelo=val["real"], ingenuo=val["real"] + 10, estacional=val["real"] + 20,
                     media4=val["real"] + 30)
    sig = pd.DataFrame({"tienda": [1, 2], "categoria": ["Depto 01", "Depto 01"], "fecha": pd.to_datetime(["2012-11-02"] * 2),
                        "pronostico": [110.0, 55.0], "fuente": ["modelo", "modelo"], "modelo": [110.0, 55.0],
                        "ingenuo": [100.0, 50.0], "estacional": [90.0, 45.0], "media4": [95.0, 48.0], "festivo": [0, 0]})
    # Ventas 3: una alerta real en la tienda 2 (cerca de Semana Santa) y dos segmentos
    an = pd.DataFrame({"tienda": [1, 1, 2, 2], "fecha": pd.to_datetime(["2012-02-03", "2012-02-10"] * 2),
                       "ventas": [100.0, 110.0, 50.0, 80.0], "esperado": [100.0, 100.0, 50.0, 50.0],
                       "r_estacional": 0.0, "r_reciente": 0.0, "mezcla": 0.0, "puntaje": [0.1, 0.2, 0.1, 1.5],
                       "alerta": [False, False, False, True], "alerta_regla_20": [False, False, False, True],
                       "motivo": [None, None, None, "venta"], "direccion": [None, None, None, "sube"],
                       "departamento": [None, None, None, "Depto 01"], "cambio_departamento": [None, None, None, 30.0],
                       "evento": [None, None, None, "Semana Santa"]})
    seg = pd.DataFrame({"tienda": [1, 2], "tipo": ["A", "B"], "tamano": [150000, 40000], "venta_semanal": [100.0, 50.0],
                        "crecimiento": [0.1, 0.1], "temporada": [0.3, 0.0], "segmento": [0, 1],
                        "nombre_segmento": ["Grandes", "Pequeñas"]})
    metodo = {"recall": 0.8, "recall_caida": 0.9, "recall_pico": 0.7, "recall_quiebre": 0.8, "falsas_por_tienda_anio": 0.5, "precision": 0.7}
    v3 = {"anomalias": {"metodo_produccion": "regla_doble", "metodos": [{"metodo": "regla_doble", **metodo},
                                                                        {"metodo": "regla_20", **metodo}]},
          "segmentacion": {"tiendas": {"k": 2, "siluetas": {"2": 0.46}, "ari_frente_al_tipo": 0.25},
                           "error_pronostico_por_clase": [{"grupo": "ABC", "clase": "A", "combinado": 0.08, "mejor_regla": 0.1, "mejora": 0.2}]},
          "registro": {"modelo_anomalias_ventas": {"version": "1.0.0", "sha256": "abc"}}}
    cfg = Config(jwt_secreto=secrets.token_urlsafe(48), max_intentos_login=5, ventana_intentos_s=300)
    almacen = AlmacenMemoria()
    clave = "Pr-" + secrets.token_urlsafe(12) + "9a"
    almacen.crear_usuario({"usuario": "anal1", "hash": hashear(clave), "rol": "analista", "nombre": "",
                           "activo": True, "creado": ahora()})
    c = TestClient(crear_app(cfg=cfg, almacen=almacen, servicio=ServicioVacio(),
                             ventas=DatosVentas(ventas, tiendas, {"filas_plata": len(ventas)}, val, sig,
                                                {"version": "1.0.0"}, anomalias=an, segmentos=seg, v3=v3)))
    r = c.post("/auth/token", data={"username": "anal1", "password": clave})
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return c


# ----------------------------------------------------------------------------- API
def test_ventas_exige_token(cliente):
    assert TestClient(cliente.app).get("/datos/ventas/resumen").status_code == 401


def test_resumen_general(cliente):
    j = cliente.get("/datos/ventas/resumen").json()
    k = j["kpis"]
    assert k["semanas"] == 4 and k["tiendas"] == 2 and k["categorias"] == 2
    assert k["ventas_total"] == pytest.approx((100 + 10) * 1.5 * (1 + 2 + 1.1 + 2.2))
    assert k["efecto_festivo"] == pytest.approx(1.0)          # las semanas festivas venden el doble
    assert k["crecimiento_2012"] == pytest.approx(0.1)       # 2012 vende 10 % mas en las mismas semanas
    assert [f["festivo"] for f in j["festivos"]] == ["Super Bowl"]
    assert j["tiendas"][0]["nombre"] == "Tienda 1 (A)"


def test_filtros(cliente):
    j = cliente.get("/datos/ventas/resumen", params={"tienda": 2, "categoria": "Depto 02"}).json()
    assert j["kpis"]["tiendas"] == 1 and j["kpis"]["ventas_total"] == pytest.approx(5 * (1 + 2) * (1 + 1.1))
    assert cliente.get("/datos/ventas/resumen", params={"tipo": "A"}).json()["kpis"]["tiendas"] == 1
    op = cliente.get("/datos/ventas/opciones").json()
    assert op["tipos"] == ["A", "B"] and op["categorias"] == ["Depto 01", "Depto 02"]


def test_filtros_invalidos(cliente):
    assert cliente.get("/datos/ventas/resumen", params={"tienda": 99}).status_code == 404
    assert cliente.get("/datos/ventas/resumen", params={"tipo": "Z"}).status_code == 404
    assert cliente.get("/datos/ventas/resumen", params={"tipo": "a; drop"}).status_code == 422
    assert cliente.get("/datos/ventas/resumen", params={"tienda": "uno"}).status_code == 422
    assert cliente.get("/datos/ventas/resumen", params={"categoria": "x" * 200}).status_code == 422


def test_pronostico(cliente):
    j = cliente.get("/datos/ventas/pronostico").json()
    assert j["disponible"] and j["registro"]["version"] == "1.0.0"
    assert j["siguiente"]["fecha"] == "2012-11-02" and j["siguiente"]["pronostico"] == 165.0 and j["siguiente"]["series"] == 2
    c = j["cortes"][0]
    assert c["wmae"]["combinado"] == 0 and c["wmae"]["ingenuo"] == 10.0    # la semana rellenada no cuenta
    assert c["mejor_ingenuo"] == "ingenuo" and c["mejora_vs_mejor_ingenuo"] == 1.0
    assert c["semanas"]["real"] == [150.0, 200.0]
    j = cliente.get("/datos/ventas/pronostico", params={"tipo": "B"}).json()
    assert j["siguiente"]["pronostico"] == 55.0 and j["siguiente"]["series"] == 1
    assert cliente.get("/datos/ventas/pronostico", params={"tienda": 99}).status_code == 404
    assert TestClient(cliente.app).get("/datos/ventas/pronostico").status_code == 401


def test_pronostico_no_disponible_sin_tablas():
    dv = DatosVentas(pd.DataFrame({"tienda": [1], "categoria": ["Depto 01"], "fecha": pd.to_datetime(["2012-01-06"]),
                                   "ventas": [1.0], "festivo": [False]}),
                     pd.DataFrame({"tienda": [1], "tipo": ["A"], "tamano": [1]}), {})
    assert dv.pronostico() == {"disponible": False, "motivo": "Falta ejecutar el notebook analisis/14_ventas_pronostico.ipynb"}


def test_patrones(cliente):
    j = cliente.get("/datos/ventas/patrones").json()
    assert j["disponible"]
    a = j["anomalias"]
    assert a["alertas"] == 1 and a["con_evento"] == 1 and a["alertas_regla_20"] == 1 and a["evaluadas"] == 4
    assert a["lista"][0]["tienda"] == 2 and a["lista"][0]["evento"] == "Semana Santa"
    assert a["lista"][0]["cambio_vs_esperado"] == pytest.approx(0.6)
    assert a["semanal"]["alertas"] == [0, 1] and a["metodo_produccion"] == "regla_doble" and "tienda" not in a
    assert j["segmentos"]["k"] == 2 and [r["tiendas"] for r in j["segmentos"]["resumen"]] == [1, 1]
    abc = j["abc"]   # Depto 01 vende 10 veces mas que Depto 02: es A; Depto 02 cae en B (suma el ultimo 9 %)
    assert [(c["categoria"], c["abc"]) for c in abc["categorias"]] == [("Depto 01", "A"), ("Depto 02", "B")]
    assert abc["error_pronostico"][0]["clase"] == "A"
    # Con una tienda: su serie y solo sus alertas; el ABC por tienda no trae el error de la cadena
    j = cliente.get("/datos/ventas/patrones", params={"tienda": 1}).json()
    assert j["anomalias"]["alertas"] == 0 and j["anomalias"]["tienda"]["esperado"] == [100.0, 100.0]
    assert j["abc"]["error_pronostico"] is None
    assert [t["elegida"] for t in j["segmentos"]["tiendas"]] == [True, False]
    # Con categoria: filtra las alertas por el departamento que las explica y marca la categoria en el ABC
    j = cliente.get("/datos/ventas/patrones", params={"categoria": "Depto 02"}).json()
    assert j["anomalias"]["alertas"] == 0 and j["abc"]["elegida"] == "Depto 02"
    assert cliente.get("/datos/ventas/patrones", params={"tipo": "Z"}).status_code == 404
    assert TestClient(cliente.app).get("/datos/ventas/patrones").status_code == 401


def test_patrones_no_disponible_sin_tablas():
    dv = DatosVentas(pd.DataFrame({"tienda": [1], "categoria": ["Depto 01"], "fecha": pd.to_datetime(["2012-01-06"]),
                                   "ventas": [1.0], "festivo": [False]}),
                     pd.DataFrame({"tienda": [1], "tipo": ["A"], "tamano": [1]}), {})
    j = dv.patrones()
    assert not j["disponible"] and "15_ventas" in j["motivo"] and j["abc"]["conteo"]["A"] == 1


# ----------------------------------------------------------------------------- semanas anormales y ABC (Ventas 3)
def _cubo_estable(n_tiendas=3, n_semanas=110, n_deptos=4, semilla=1):
    rng = np.random.default_rng(semilla)
    base = np.array([50.0, 30.0, 15.0, 5.0])[:n_deptos]
    return base[None, None, :] * rng.normal(1, 0.02, (n_tiendas, n_semanas, n_deptos))


def test_regla_doble_ignora_lo_que_solo_cambia_frente_a_una_referencia():
    X = _cubo_estable()
    X[0, 100] *= 1.4                         # pico solo esa semana: sube frente al anio pasado Y frente a las recientes
    X[1, 100 - 52] *= 0.5                    # el anio pasado tuvo una caida: hoy "sube" frente al anio pasado, no frente a las recientes
    semanas = pd.date_range("2010-02-05", periods=X.shape[1], freq="7D")
    f = A.caracteristicas(X, np.array([1, 2, 3]), semanas).set_index(["tienda", "w"])
    assert f.loc[(1, 100), "r_doble"] == pytest.approx(np.log(1.4), abs=0.05)
    assert f.loc[(2, 100), "r_estacional"] > 0.5 and f.loc[(2, 100), "r_doble"] == 0.0


def test_quiebre_de_departamento_cambia_la_mezcla():
    X = _cubo_estable()
    semanas = pd.date_range("2010-02-05", periods=X.shape[1], freq="7D")
    X2, et = A.inyectar(X, semanas, semilla=7, desde=str(semanas[80].date()), fraccion=0.2)
    assert len(et) == round(3 * 30 * 0.2) and set(et["tipo"]) == {"caida", "pico", "quiebre"}
    q = et[et["tipo"] == "quiebre"].iloc[0]
    assert X2[q.s, q.w, 0] == 0.0 and q.efecto_total == pytest.approx(-0.5, abs=0.05)   # el depto mas grande vende la mitad
    f = A.caracteristicas(X2, np.array([1, 2, 3]), semanas).set_index(["tienda", "w"])
    assert f.loc[(int(q.s) + 1, int(q.w)), "mezcla"] > 0.4


def test_abc_xyz():
    fechas = pd.date_range("2026-01-02", periods=8, freq="7D")
    df = pd.concat([pd.DataFrame({"fecha": fechas, "categoria": "Arroz", "ventas": 800.0}),
                    pd.DataFrame({"fecha": fechas, "categoria": "Aceite", "ventas": [125.0, 75.0] * 4}),
                    pd.DataFrame({"fecha": fechas, "categoria": "Velas", "ventas": [0.0] * 7 + [100.0]})])
    c = abc_xyz(df)
    assert c.index.tolist() == ["Arroz", "Aceite", "Velas"]
    assert c["abc"].tolist() == ["A", "B", "C"] and c["xyz"].tolist() == ["X", "Y", "Z"]
    assert c["acumulado"].iloc[-1] == pytest.approx(1.0)


def test_calendario_semana_santa():
    assert pascua(2011).isoformat() == "2011-04-24" and pascua(2012).isoformat() == "2012-04-08"
    assert evento_cercano("2012-04-06") == "Semana Santa" and evento_cercano("2012-02-17") is None


# ----------------------------------------------------------------------------- pronostico (ventas/pronostico.py)
def test_rejilla_rellena_huecos_y_rezago_anual_por_fecha():
    semanas = pd.date_range("2010-02-05", periods=60, freq="7D")
    v = pd.DataFrame({"tienda": 1, "categoria": "Depto 01", "fecha": semanas, "ventas": range(60)})
    v = v[v["fecha"] != semanas[10]]                        # falta una semana
    otra = pd.DataFrame({"tienda": 1, "categoria": "Depto 02", "fecha": semanas[5:], "ventas": 1.0})
    g = P.rejilla(pd.concat([v, otra]))
    assert len(g) == 60 + 55 and int(g["relleno"].sum()) == 1
    assert g.loc[g["relleno"], "ventas"].tolist() == [0.0]
    ctx = pd.DataFrame({"tienda": 1, "fecha": semanas, "festivo": False, "temperatura_c": 0.0, "combustible_usd_galon": 3.0,
                        "ipc": 200.0, "desempleo_pct": 8.0, **{f"descuento_{i}": None for i in range(1, 6)}})
    d = P.variables(g, ctx, pd.DataFrame({"tienda": [1], "tipo": ["A"], "tamano": [1000]}))
    s1 = d[d["categoria"] == "Depto 01"].set_index("fecha")
    assert s1.loc[semanas[59], "lag52"] == 7.0              # la venta de 52 semanas antes, no la de 52 filas antes
    assert s1.loc[semanas[11], "lag1"] == 0.0               # la semana faltante cuenta como 0
    assert s1.loc[semanas[11], "media4"] == pytest.approx((7 + 8 + 9 + 0) / 4)


def test_temporada_alta_y_sistema_combinado():
    f = pd.Series(pd.to_datetime(["2011-11-18", "2011-11-25", "2011-12-23", "2012-01-06", "2012-01-13", "2012-02-03"]))
    d = pd.DataFrame({"fecha": f, "dias_a_navidad": (pd.to_datetime(f.dt.year.astype(str) + "-12-25") - f).dt.days,
                      "lag1": 10.0, "lag52": 99.0, "media4": 10.0})
    assert P.en_temporada_alta(d).tolist() == [False, True, True, True, False, False]
    assert P.combinar(d, pd.Series([1.0] * 6)).tolist() == [1.0, 99.0, 99.0, 99.0, 1.0, 1.0]


def test_wmae_pesa_festivos():
    assert P.wmae([10, 10], [0, 10], [True, False]) == pytest.approx(50 / 6)


# ----------------------------------------------------------------------------- formato minimo
def test_formato_minimo_un_solo_punto_de_venta():
    df = validar(pd.DataFrame({"fecha": ["2026-01-02", "2026-01-09"], "categoria": ["Bebidas", "Bebidas"],
                               "ventas": ["120000", 95000]}))
    assert df["tienda"].tolist() == ["1", "1"] and df["ventas"].dtype == float and not df["festivo"].any()


def test_formato_minimo_rechaza_errores():
    with pytest.raises(FormatoInvalido, match="ventas"):
        validar(pd.DataFrame({"fecha": ["2026-01-02"], "categoria": ["Aseo"]}))
    with pytest.raises(FormatoInvalido, match="no se pudieron leer"):
        validar(pd.DataFrame({"fecha": ["ayer"], "categoria": ["Aseo"], "ventas": [1]}))
    with pytest.raises(FormatoInvalido, match="repiten"):
        validar(pd.DataFrame({"fecha": ["2026-01-02"] * 2, "categoria": ["Aseo"] * 2, "ventas": [1, 2]}))


# ----------------------------------------------------------------------------- limpieza (ELT)
def test_limpieza_quita_duplicados_y_completa_festivos():
    sales = pd.DataFrame({"Store": [1, 1, 1, 1], "Dept": [1, 1, 1, 1],
                          "Date": ["05/02/2010", "12/02/2010", "12/02/2010", "19/02/2010"],
                          "Weekly_Sales": [10.0, 20.0, 20.0, -1.0], "IsHoliday": [False, None, None, False]})
    features = pd.DataFrame({"Store": [1] * 3, "Date": ["05/02/2010", "12/02/2010", "19/02/2010"],
                             "Temperature": [32.0, 212.0, 50.0], "Fuel_Price": [2.5] * 3,
                             **{f"MarkDown{i}": [None] * 3 for i in range(1, 6)},
                             "CPI": [211.0] * 3, "Unemployment": [8.1] * 3, "IsHoliday": [False, True, False]})
    stores = pd.DataFrame({"Store": [1], "Type": ["A"], "Size": [None]})
    stores = pd.concat([stores, pd.DataFrame({"Store": [2], "Type": ["A"], "Size": [100.0]})], ignore_index=True)
    users = pd.DataFrame({"users": ["Ana Pérez"], "stores": ["1-2"]})
    plata, rep = limpiar({"sales": sales, "features": features, "stores": stores, "users": users})
    v = plata["ventas_semanal"]
    assert len(v) == 3 and rep["filas_duplicadas"] == 1
    assert v["festivo"].tolist() == [False, True, False] and rep["festivo_vacio"] == 1
    assert rep["ventas_negativas"] == 1
    assert plata["ventas_contexto"]["temperatura_c"].tolist() == [0.0, 100.0, 10.0]
    assert plata["ventas_tiendas"]["tamano"].tolist() == [100, 100] and rep["tamano_imputado"] == [1]
    ut = plata["ventas_usuarios_tiendas"]
    assert "Ana" not in ut.to_string() and sorted(ut["tienda"]) == [1, 2]
