"""Pruebas de la API (Hito 7.1): funcionalidad y seguridad.

Ejecutar desde la raiz del proyecto:
    python -m pytest tests -v

Usan un almacen en memoria (no tocan MongoDB) y una clave JWT generada al azar en cada corrida.
Necesitan los modelos de modelos/artefactos y la tabla oro de telemetria (si faltan, se saltan).
"""
import os
import secrets
import time
from datetime import datetime, timedelta, timezone

import jwt
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.almacen import AlmacenMemoria, ahora
from api.config import RAIZ, Config
from api.seguridad import hashear

LAKE = os.path.join(RAIZ, "datos", "lake")
CAMPOS = ["minuto", "solicitudes_por_min", "latencia_media", "latencia_p95", "latencia_desv", "tasa_error",
          "longitud_cola", "uso_conexiones_bd", "es_quincena"]
pytestmark = pytest.mark.skipif(
    not os.path.exists(os.path.join(RAIZ, "modelos", "artefactos", "modelo_recomendador.joblib"))
    or not os.path.exists(os.path.join(LAKE, "oro", "telemetria_minuto.parquet")),
    reason="faltan modelos o datos del lake (ver INSTALACION.md)")


# ----------------------------------------------------------------------------- preparacion
@pytest.fixture(scope="module")
def entorno():
    from api.aplicacion import crear_app
    from api.servicio_modelos import ServicioModelos
    cfg = Config(jwt_secreto=secrets.token_urlsafe(48), max_intentos_login=5, ventana_intentos_s=300)
    almacen = AlmacenMemoria()
    claves = {}
    for usuario, rol in [("admin1", "admin"), ("oper1", "operador"), ("anal1", "analista")]:
        claves[usuario] = "Pr-" + secrets.token_urlsafe(12) + "9a"   # contrasenas de prueba, solo en memoria
        almacen.crear_usuario({"usuario": usuario, "hash": hashear(claves[usuario]), "rol": rol,
                               "nombre": "", "activo": True, "creado": ahora()})
    app = crear_app(cfg=cfg, almacen=almacen, servicio=ServicioModelos())
    return {"cliente": TestClient(app), "cfg": cfg, "almacen": almacen, "claves": claves}


@pytest.fixture(scope="module")
def datos():
    tel = pd.read_parquet(os.path.join(LAKE, "oro", "telemetria_minuto.parquet"))
    fallas = pd.read_parquet(os.path.join(LAKE, "plata", "fallas.parquet"))
    return tel, fallas


def token(e, usuario):
    r = e["cliente"].post("/auth/token", data={"username": usuario, "password": e["claves"][usuario]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def ventana(tel, esc, desde, hasta):
    z = tel[(tel["id_simulacion"] == esc) & tel["minuto"].between(desde, hasta)].sort_values("minuto")
    return [{c: (int(r[c]) if c in ("minuto", "solicitudes_por_min", "es_quincena") else float(r[c])) for c in CAMPOS}
            for _, r in z.iterrows()]


# ----------------------------------------------------------------------------- autenticacion
def test_salud_es_publica(entorno):
    r = entorno["cliente"].get("/salud")
    assert r.status_code == 200 and r.json()["estado"] == "ok"


def test_login_correcto_y_cabeceras_de_seguridad(entorno):
    r = entorno["cliente"].post("/auth/token", data={"username": "oper1", "password": entorno["claves"]["oper1"]})
    assert r.status_code == 200
    assert r.json()["rol"] == "operador"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Cache-Control"] == "no-store"


def test_login_no_revela_si_el_usuario_existe(entorno):
    c = entorno["cliente"]
    a = c.post("/auth/token", data={"username": "anal1", "password": "otra-cosa-123"})
    b = c.post("/auth/token", data={"username": "nadie", "password": "otra-cosa-123"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_usuario_no_distingue_mayusculas(entorno):
    c = entorno["cliente"]
    r = c.post("/auth/token", data={"username": "  Oper1 ", "password": entorno["claves"]["oper1"]})
    assert r.status_code == 200 and r.json()["rol"] == "operador"
    # La contrasena si distingue mayusculas
    assert c.post("/auth/token", data={"username": "OPER1", "password": entorno["claves"]["oper1"].upper()}).status_code == 401
    # Un admin no puede crear 'OPER1' como cuenta distinta de 'oper1'
    ad = token(entorno, "admin1")
    dup = {"usuario": "OPER1", "contrasena": "Segura-" + secrets.token_hex(4) + "X", "rol": "analista"}
    assert c.post("/usuarios", headers=ad, json=dup).status_code == 409


def test_inyeccion_en_usuario_no_funciona(entorno):
    r = entorno["cliente"].post("/auth/token", data={"username": '{"$ne": null}', "password": "x"})
    assert r.status_code == 401


def test_fuerza_bruta_bloquea_el_login(entorno):
    c = entorno["cliente"]
    entorno["almacen"].crear_usuario({"usuario": "victima", "hash": hashear("Correcta-123456"), "rol": "analista",
                                      "nombre": "", "activo": True})
    for _ in range(5):
        assert c.post("/auth/token", data={"username": "victima", "password": "mala"}).status_code == 401
    # Despues de 5 fallos, ni siquiera la contrasena correcta entra
    assert c.post("/auth/token", data={"username": "victima", "password": "Correcta-123456"}).status_code == 429


def test_contrasenas_se_guardan_con_argon2(entorno):
    h = entorno["almacen"].buscar_usuario("oper1")["hash"]
    assert h.startswith("$argon2id$") and entorno["claves"]["oper1"] not in h


@pytest.mark.parametrize("cabecera", [
    None,
    {"Authorization": "Bearer abc.def.ghi"},
    {"Authorization": "Basic b3BlcjE6eA=="},
])
def test_sin_token_valido_responde_401(entorno, cabecera):
    assert entorno["cliente"].get("/usuarios/yo", headers=cabecera or {}).status_code == 401


def test_token_vencido_o_falsificado(entorno):
    cfg, c = entorno["cfg"], entorno["cliente"]
    pasado = datetime.now(timezone.utc) - timedelta(hours=2)
    vencido = jwt.encode({"sub": "admin1", "rol": "admin", "iat": pasado, "exp": pasado + timedelta(minutes=30)},
                         cfg.jwt_secreto, algorithm="HS256")
    otra_clave = jwt.encode({"sub": "admin1", "rol": "admin", "iat": datetime.now(timezone.utc),
                             "exp": datetime.now(timezone.utc) + timedelta(minutes=30)},
                            secrets.token_urlsafe(48), algorithm="HS256")
    sin_firma = jwt.encode({"sub": "admin1", "rol": "admin", "iat": int(time.time()), "exp": int(time.time()) + 600},
                           key=None, algorithm="none")
    for t in (vencido, otra_clave, sin_firma):
        assert c.get("/usuarios/yo", headers={"Authorization": f"Bearer {t}"}).status_code == 401


def test_cambiar_el_rol_dentro_del_token_no_sirve(entorno):
    # Un analista que fabrique un token con rol admin necesitaria la clave; y aunque la tuviera,
    # el rol del token debe coincidir con el guardado en la base
    cfg = entorno["cfg"]
    t = jwt.encode({"sub": "anal1", "rol": "admin", "iat": datetime.now(timezone.utc),
                    "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}, cfg.jwt_secreto, algorithm="HS256")
    assert entorno["cliente"].get("/auditoria", headers={"Authorization": f"Bearer {t}"}).status_code == 401


# ----------------------------------------------------------------------------- roles
def test_roles(entorno):
    c = entorno["cliente"]
    an, op, ad = token(entorno, "anal1"), token(entorno, "oper1"), token(entorno, "admin1")
    assert c.get("/modelos", headers=an).status_code == 200
    assert c.post("/prediccion", headers=an, json={"minutos": []}).status_code == 403
    assert c.post("/recomendacion", headers=an, json={}).status_code == 403
    assert c.get("/auditoria", headers=op).status_code == 403
    assert c.get("/usuarios", headers=op).status_code == 403
    assert c.get("/auditoria", headers=ad).status_code == 200
    assert c.get("/usuarios/yo", headers=op).json()["rol"] == "operador"


def test_admin_crea_usuarios_con_validacion(entorno):
    c, ad = entorno["cliente"], token(entorno, "admin1")
    nuevo = {"usuario": "nuevo.op", "contrasena": "Segura-" + secrets.token_hex(4) + "X", "rol": "operador"}
    assert c.post("/usuarios", headers=ad, json=nuevo).status_code == 201
    assert c.post("/usuarios", headers=ad, json=nuevo).status_code == 409            # duplicado
    assert c.post("/usuarios", headers=ad, json={**nuevo, "usuario": "x2", "contrasena": "corta"}).status_code == 422
    assert c.post("/usuarios", headers=ad, json={**nuevo, "usuario": "x3", "contrasena": "solominusculas"}).status_code == 422
    assert c.post("/usuarios", headers=ad, json={**nuevo, "usuario": "x4", "rol": "root"}).status_code == 422
    assert c.post("/usuarios", headers=ad, json={**nuevo, "usuario": "x5", "es_admin": True}).status_code == 422
    assert c.post("/usuarios", headers=ad, json={**nuevo, "usuario": "Mal Nombre"}).status_code == 422
    lista = c.get("/usuarios", headers=ad).json()
    assert any(u["usuario"] == "nuevo.op" for u in lista)
    assert all("hash" not in u and "contrasena" not in u for u in lista)


# ----------------------------------------------------------------------------- prediccion
def test_prediccion_valida_la_entrada(entorno, datos):
    tel, _ = datos
    c, op = entorno["cliente"], token(entorno, "oper1")
    base = ventana(tel, "esc_0015", 100, 159)
    assert c.post("/prediccion", headers=op, json={"minutos": base[:10]}).status_code == 422          # pocos minutos
    hueco = base[:20] + base[21:]
    assert c.post("/prediccion", headers=op, json={"minutos": hueco}).status_code == 422             # no consecutivos
    malo = [dict(m) for m in base]; malo[-1]["tasa_error"] = 1.5
    assert c.post("/prediccion", headers=op, json={"minutos": malo}).status_code == 422              # fuera de rango
    extra = [dict(m) for m in base]; extra[-1]["comando"] = "rm -rf"
    assert c.post("/prediccion", headers=op, json={"minutos": extra}).status_code == 422             # campo extra
    texto = [dict(m) for m in base]; texto[-1]["latencia_p95"] = "mucho"
    assert c.post("/prediccion", headers=op, json={"minutos": texto}).status_code == 422             # tipo
    assert c.post("/prediccion", headers=op, json={"minutos": base, "servicio": "a/../b"}).status_code == 422


def test_prediccion_normal_e_incidente(entorno, datos):
    tel, fallas = datos
    c, op = entorno["cliente"], token(entorno, "oper1")
    f = fallas[(fallas["id_simulacion"] == "esc_0015") & (fallas["id_falla"] == 1)].iloc[0]
    ini = int(f["inicio_min"])
    # Minuto tranquilo, una hora antes de la falla
    r = c.post("/prediccion", headers=op, json={"minutos": ventana(tel, "esc_0015", ini - 120, ini - 61)})
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "normal"
    # Cinco minutos dentro de la falla
    r = c.post("/prediccion", headers=op, json={"minutos": ventana(tel, "esc_0015", ini - 55, ini + 4)})
    j = r.json()
    assert j["estado"] == "incidente" and j["deteccion"]["alerta"]
    assert set(j["version_modelos"]) >= {"modelo_deteccion_temporal", "modelo_anticipacion"}


# ----------------------------------------------------------------------------- recomendacion
def test_lof_exige_dos_minutos_seguidos(datos):
    # LOF se valido con 2 minutos seguidos sobre el umbral (notebook 06). Con 1 solo minuto daba ~9 falsas
    # alarmas por dia en vez de 0,29. Se reemplaza el LOF por uno de juguete para controlar los puntajes.
    import numpy as np
    from api.esquemas import Minuto
    from api.servicio_modelos import ServicioModelos

    class LofDeJuguete:
        def __init__(self, puntajes):
            self.puntajes = np.asarray(puntajes, float)

        def score_samples(self, x):
            return -self.puntajes[-len(x):]

    tel, _ = datos
    minutos = [Minuto(**m) for m in ventana(tel, "esc_0015", 100, 159)]
    s = ServicioModelos()
    original = s.m["modelo_lof"]
    casos = [([0.5] * 58 + [0.5, 2.0], False),   # un solo minuto raro: no alerta
             ([0.5] * 58 + [2.0, 0.5], False),   # el raro ya paso: no alerta
             ([0.5] * 58 + [2.0, 2.0], True)]    # dos minutos seguidos: alerta
    for puntajes, esperado in casos:
        s.m["modelo_lof"] = {**original, "modelo": LofDeJuguete(puntajes), "umbral": 1.0}
        a = s.predecir("prueba", minutos)["anomalia"]
        assert a["alerta"] is esperado, puntajes
        assert a["puntaje"] == puntajes[-1] and "2 minutos" in a["regla"]


def test_recomendacion_por_tipo(entorno, datos):
    tel, fallas = datos
    c, op = entorno["cliente"], token(entorno, "oper1")
    esperado = {"saturacion": "RB-03", "errores": "RB-02", "latencia": "RB-01"}
    prueba = fallas[fallas["id_simulacion"].isin(["esc_0015", "esc_0007", "esc_0009", "esc_0010"])]
    vistos = set()
    for _, f in prueba.iterrows():
        if f["tipo"] in vistos:
            continue
        ini = int(f["inicio_min"])
        r = c.post("/recomendacion", headers=op, json={"inicio_incidente": ini, "minutos": ventana(tel, f["id_simulacion"], ini - 5, ini + 2)})
        assert r.status_code == 200, r.text
        assert r.json()["codigo_runbook"] == esperado[f["tipo"]], (f["tipo"], r.json()["explicacion"])
        assert r.json()["minutos_observados"] == 3 and len(r.json()["pasos"]) > 0
        vistos.add(f["tipo"])
    assert vistos == set(esperado)


def test_recomendacion_valida_entrada(entorno, datos):
    tel, _ = datos
    c, op = entorno["cliente"], token(entorno, "oper1")
    m = ventana(tel, "esc_0015", 200, 207)
    assert c.post("/recomendacion", headers=op, json={"inicio_incidente": 500, "minutos": m}).status_code == 422
    muchas = [["x" * 10] * 600] * 10
    assert c.post("/recomendacion", headers=op, json={"inicio_incidente": 205, "minutos": m, "lineas_log": muchas}).status_code == 422


# ----------------------------------------------------------------------------- auditoria
def test_auditoria_registra_quien_hizo_que(entorno):
    c, ad = entorno["cliente"], token(entorno, "admin1")
    ev = c.get("/auditoria", headers=ad, params={"limite": 1000}).json()
    rutas = {(e["usuario"], e["ruta"], e["estado"]) for e in ev}
    assert ("oper1", "/prediccion", 200) in rutas
    assert ("anal1", "/prediccion", 403) in rutas
    assert any(e["ruta"] == "/auth/token" and e["estado"] == 401 and e.get("detalle", {}).get("login") == "fallido" for e in ev)
    assert any(e["ruta"] == "/auth/token" and e["estado"] == 429 for e in ev)
    pred = next(e for e in ev if e["ruta"] == "/prediccion" and e["estado"] == 200)
    assert "version_modelos" in pred["detalle"] and "p_deteccion" in pred["detalle"]
    # La auditoria nunca guarda contrasenas
    assert not any(v in str(ev) for v in entorno["claves"].values())


# ----------------------------------------------------------------------------- tablero (Hito 7.2)
def test_tablero_estatico_con_csp(entorno):
    c = entorno["cliente"]
    r = c.get("/tablero/")
    assert r.status_code == 200 and "Mi Tienda Inteligente" in r.text
    assert 'href="#monitoreo"' in r.text and 'href="#ventas"' in r.text   # los dos modulos del portal
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self' https://cdnjs.cloudflare.com" in csp and "frame-ancestors 'none'" in csp
    assert "<script>" not in r.text and "style=" not in r.text            # nada en linea: la CSP lo bloquearia
    assert c.get("/", follow_redirects=False).headers["location"] == "/tablero/"


def test_datos_del_tablero(entorno):
    c, an = entorno["cliente"], token(entorno, "anal1")
    assert c.get("/datos/escenarios").status_code == 401
    lista = c.get("/datos/escenarios", headers=an).json()
    assert len(lista) == 120 and {"prueba", "no_visto"} <= {e["conjunto"] for e in lista}
    d = c.get("/datos/escenarios/esc_0015", headers=an).json()
    assert len(d["serie"]["minuto"]) == 1440 and d["conjunto"] == "prueba"
    assert d["metricas"]["modelo_combinado"]["recall_incidentes"] == 1.0
    assert [i["runbook"] for i in d["incidentes"]] == ["RB-03", "RB-02", "RB-03"]
    assert all(i["pasos"] for i in d["incidentes"])
    assert c.get("/datos/escenarios/esc_9999", headers=an).status_code == 404
    assert c.get("/datos/escenarios/..%2F..%2Fetc", headers=an).status_code in (404, 422)
    assert c.get("/datos/escenarios/esc_0015;drop", headers=an).status_code == 422


# ----------------------------------------------------------------------------- registro de modelos (Hito 7.3)
def test_modelos_y_registro(entorno):
    c, an = entorno["cliente"], token(entorno, "anal1")
    info = c.get("/modelos", headers=an).json()
    assert info["modelo_anticipacion"]["version"] and len(info["modelo_anticipacion"]["sha256"]) == 64
    reg = c.get("/modelos/registro", headers=an).json()
    ant = reg["modelos"]["modelo_anticipacion"]
    assert any("retirada" in v for v in ant["versiones"])             # la version con el error queda en el historial
    assert c.get("/modelos/registro").status_code == 401


def test_artefacto_alterado_no_se_carga(tmp_path):
    """Un .joblib modificado (o reentrenado sin registrar) no debe cargarse: un pickle ejecuta codigo."""
    import shutil
    from api.servicio_modelos import ARTEFACTOS, NOMBRES, ModeloNoConfiable, ServicioModelos
    for n in NOMBRES + ["escalador"]:
        shutil.copy(os.path.join(ARTEFACTOS, f"{n}.joblib"), tmp_path / f"{n}.joblib")
    with open(tmp_path / "modelo_recomendador.joblib", "ab") as fh:
        fh.write(b"\x00")                                               # un solo byte cambiado
    with pytest.raises(ModeloNoConfiable):
        ServicioModelos(carpeta=str(tmp_path))
    with pytest.raises(ModeloNoConfiable):
        ServicioModelos(carpeta=str(tmp_path), registro={"modelos": {}})  # modelo no registrado


def test_prediccion_audita_version_del_registro(entorno, datos):
    tel, _ = datos
    c, op, ad = entorno["cliente"], token(entorno, "oper1"), token(entorno, "admin1")
    c.post("/prediccion", headers=op, json={"minutos": ventana(tel, "esc_0015", 100, 159)})
    ev = next(e for e in c.get("/auditoria", headers=ad).json() if e["ruta"] == "/prediccion" and e["estado"] == 200)
    assert ev["detalle"]["version_modelos"]["modelo_anticipacion"].startswith("1.1.0+")
