"""Pruebas del paso V4: calendario colombiano, lectura de archivos de pequeños negocios, pronóstico y la
ruta de la API que recibe el archivo. Usan datos simulados en memoria: no necesitan el lake ni MongoDB."""
import json
import secrets
from datetime import date

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.almacen import AlmacenMemoria, ahora
from api.config import Config
from api.seguridad import hashear
from ventas import ejemplo_negocio as ej
from ventas.calendario import calendario_colombia, dias_pago, festivos_colombia
from ventas.formato import FormatoInvalido
from ventas.negocio import analizar_archivo, leer_archivo, numero, preparar, pronosticar_negocio


# ----------------------------------------------------------------------------- calendario colombiano
def test_festivos_2026():
    esperados = ["01-01", "01-12", "03-23", "04-02", "04-03", "05-01", "05-18", "06-08", "06-15", "06-29",
                 "07-20", "08-07", "08-17", "10-12", "11-02", "11-16", "12-08", "12-25"]
    assert [d.strftime("%m-%d") for d in festivos_colombia(2026)] == esperados


def test_dos_festivos_el_mismo_lunes():
    f = festivos_colombia(2025)        # San Pedro (domingo 29) y Sagrado Corazón caen el lunes 30 de junio
    assert len(f) == 17
    assert "San Pedro" in f[date(2025, 6, 30)] and "Sagrado Corazón" in f[date(2025, 6, 30)]


def test_dia_de_pago_se_corre_al_dia_habil_anterior():
    pagos = dias_pago(2026)
    assert date(2026, 2, 13) in pagos          # el 15 de febrero de 2026 es domingo
    assert date(2026, 5, 29) in pagos          # el 31 de mayo es domingo y el 30 sábado
    assert date(2026, 1, 15) in pagos


def test_calendario_semanal_marca_la_semana():
    c = calendario_colombia(["2026-12-14", "2026-12-21", "2026-11-02"], "W").set_index("fecha")
    assert c.loc["2026-12-14", "prima"] and c.loc["2026-12-14", "pago_quincena"]
    assert c.loc["2026-12-21", "temporada_navidad"] and "Navidad" in c.loc["2026-12-21", "nombre_festivo"]
    assert c.loc["2026-11-02", "festivo_co"]


# ----------------------------------------------------------------------------- lectura de archivos
@pytest.mark.parametrize("texto,valor", [("$ 1.250.000", 1250000), ("1.250.000,50", 1250000.5), ("1,250.50", 1250.5),
                                         ("1.500", 1500), ("2,5", 2.5), ("-2300", -2300), ("1250000", 1250000),
                                         ("abc", None), ("", None)])
def test_numeros_con_formato_colombiano(texto, valor):
    r = numero(pd.Series([texto]))[0]
    assert (np.isnan(r) if valor is None else r == pytest.approx(valor))


def _csv(filas, sep=";"):
    return "\n".join(sep.join(map(str, f)) for f in filas).encode("utf-8")


def test_lee_csv_de_excel_colombiano_con_alias():
    b = _csv([["Fecha", "Producto", "Valor venta"], ["15/01/2026", "Pan", "$ 12.500"], ["16/01/2026", "Pan", "13.000"]])
    df = leer_archivo(b)
    assert list(df.columns) == ["fecha", "categoria", "ventas"]
    assert df["fecha"].tolist() == [pd.Timestamp("2026-01-15"), pd.Timestamp("2026-01-16")]   # día/mes/año
    assert df["ventas"].tolist() == [12500, 13000]


def test_sin_categoria_pronostica_el_total():
    avisos = []
    df = leer_archivo(_csv([["date", "sales"], ["2026-01-01", "10"]], ","), avisos)
    assert (df["categoria"] == "Total").all() and any("total" in a for a in avisos)


@pytest.mark.parametrize("contenido,mensaje", [
    (b"PK\x03\x04resto-de-un-xlsx", "Excel"),
    (_csv([["fecha", "categoria"], ["2026-01-01", "a"]]), "ventas"),
    (_csv([["categoria", "ventas"], ["a", "1"]]), "fecha"),
    (_csv([["fecha", "ventas"]] + [["no es fecha", "x"]] * 5), "no se pudo leer"),
])
def test_archivos_invalidos(contenido, mensaje):
    with pytest.raises(FormatoInvalido, match=mensaje):
        leer_archivo(contenido)


def test_suma_filas_repetidas_y_exige_historia():
    filas = [["fecha", "categoria", "ventas"]] + [[f"2026-01-0{d}", "Pan", 100] for d in range(1, 4)] * 2
    avisos = []
    with pytest.raises(FormatoInvalido, match="al menos 8"):    # 3 fechas no alcanzan
        preparar(leer_archivo(_csv(filas)), avisos)
    assert any("sumaron 3 filas" in a for a in avisos)


def test_rechaza_ventas_mensuales():
    filas = [["fecha", "ventas"]] + [[f"2025-{m:02d}-01", 100] for m in range(1, 13)]
    with pytest.raises(FormatoInvalido, match="cada 31 días|cada 30 días"):
        preparar(leer_archivo(_csv(filas)))


# ----------------------------------------------------------------------------- pronóstico
@pytest.fixture(scope="module")
def ejemplo():
    return ej.generar(desde="2025-06-01", hasta="2026-02-28").assign(tienda="1", festivo=False)


def test_pronostico_diario_y_validado(ejemplo):
    r = pronosticar_negocio(ejemplo, "D")
    assert r["validado"] and r["horizonte"] == 14 and len(r["pronostico"]["total"]) == 14
    assert {d["categoria"] for d in r["categorias_detalle"]} == set(ej.BASE)
    ingenuo = next(m for m in r["metodos"] if m["metodo"] == "ingenuo")["error"]
    assert r["error_sistema"] < ingenuo          # elegir el método por categoría le gana a repetir la semana
    q = next(c for c in r["calendario"] if c["efecto"] == "pago_quincena")
    assert 1.1 < q["factor"] < 1.4              # el efecto puesto en la simulación es de 1,05 a 1,35
    assert all(b <= p <= a for b, p, a in zip(r["pronostico"]["bajo"], r["pronostico"]["total"], r["pronostico"]["alto"]))


def test_pronostico_semanal(ejemplo):
    sem = ejemplo.assign(fecha=ejemplo["fecha"] - pd.to_timedelta(ejemplo["fecha"].dt.day_of_week, unit="D"))
    sem = sem.groupby(["tienda", "categoria", "fecha"], as_index=False)["ventas"].sum()
    r = pronosticar_negocio(sem, "W")
    assert r["horizonte"] == 4 and r["nombre_frecuencia"] == "semanal"


def test_poca_historia_no_valida_pero_pronostica():
    df = ej.generar(desde="2026-01-01", hasta="2026-02-10").assign(tienda="1", festivo=False)
    r = pronosticar_negocio(df, "D")
    assert not r["validado"] and r["error_sistema"] is None
    assert all(d["metodo"] == "media" for d in r["categorias_detalle"])


def test_resultado_es_json_valido():
    texto = "fecha;ventas\n" + "\n".join(f"{d.strftime('%d/%m/%Y')};{0 if d.day % 7 == 0 else 1000}"
                                         for d in pd.date_range("2025-09-01", "2026-01-31"))
    r = analizar_archivo(texto.encode())
    json.dumps(r, allow_nan=False)               # sin NaN ni infinitos


# ----------------------------------------------------------------------------- API
class ServicioVacio:
    version = {}


@pytest.fixture(scope="module")
def api():
    from api.aplicacion import crear_app
    cfg = Config(jwt_secreto=secrets.token_urlsafe(48), max_intentos_login=5, ventana_intentos_s=300)
    almacen = AlmacenMemoria()
    clave = "Pr-" + secrets.token_urlsafe(12) + "9a"
    almacen.crear_usuario({"usuario": "anal1", "hash": hashear(clave), "rol": "analista", "activo": True, "creado": ahora()})
    c = TestClient(crear_app(cfg=cfg, almacen=almacen, servicio=ServicioVacio(), ventas=object()))
    t = c.post("/auth/token", data={"username": "anal1", "password": clave}).json()["access_token"]
    return {"c": c, "cab": {"Authorization": f"Bearer {t}"}, "almacen": almacen}


def _archivo_ejemplo(desde="2025-10-01", hasta="2026-01-31"):
    df = ej.generar(desde=desde, hasta=hasta)
    return df.assign(fecha=df["fecha"].dt.strftime("%d/%m/%Y")).to_csv(sep=";", index=False).encode()


def test_api_tienda_la_esquina_sin_subir_archivos(api):
    import os
    from api.config import RAIZ
    if not os.path.exists(os.path.join(RAIZ, "docs", "ejemplos", "tienda_la_esquina_simulada.csv")):
        pytest.skip("falta docs/ejemplos/tienda_la_esquina_simulada.csv")
    assert api["c"].get("/datos/ventas/negocio/ejemplo").status_code == 401
    r = api["c"].get("/datos/ventas/negocio/ejemplo", headers=api["cab"])
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["simulado"] and j["nombre_negocio"] == "Tienda La Esquina" and j["categorias"] == 10
    assert j["proyeccion"]["disponible"] and j["proyeccion"]["metodo"] == "BC"


def test_api_negocio_exige_token(api):
    r = api["c"].post("/datos/ventas/negocio", files={"archivo": ("v.csv", b"fecha;ventas\n", "text/csv")})
    assert r.status_code == 401


def test_api_negocio_pronostica_y_no_guarda_el_contenido(api):
    contenido = _archivo_ejemplo()
    r = api["c"].post("/datos/ventas/negocio", headers=api["cab"], files={"archivo": ("mis ventas.csv", contenido, "text/csv")})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["frecuencia"] == "D" and j["categorias"] == 5 and len(j["pronostico"]["fechas"]) == 14
    ev = [e for e in api["almacen"].eventos if e["ruta"] == "/datos/ventas/negocio" and e["estado"] == 200][-1]
    assert ev["detalle"]["bytes"] == len(contenido) and len(ev["detalle"]["sha256"]) == 16
    assert "Abarrotes" not in json.dumps(ev, default=str) and "mis ventas" not in json.dumps(ev, default=str)


def test_api_negocio_archivo_invalido_da_422_con_mensaje(api):
    r = api["c"].post("/datos/ventas/negocio", headers=api["cab"], files={"archivo": ("v.xlsx", b"PK\x03\x04xx", "application/octet-stream")})
    assert r.status_code == 422 and "CSV" in r.json()["detail"]


def test_api_negocio_limite_de_tamano(api):
    grande = b"fecha;ventas\n" + b"2026-01-01;1\n" * 450_000          # unos 5,4 MB
    r = api["c"].post("/datos/ventas/negocio", headers=api["cab"], files={"archivo": ("g.csv", grande, "text/csv")})
    assert r.status_code == 413
