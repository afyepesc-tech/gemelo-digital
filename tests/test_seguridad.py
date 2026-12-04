"""Pruebas de seguridad de la API (Hito 7.5).

Complementan tests/test_api.py (login, tokens, roles, fuerza bruta, validacion basica, huella de modelos).
Cada prueba ataca un punto del OWASP API Security Top 10 (2023) o una mala practica comun:

  API1  Autorizacion a nivel de objeto  -> rutas con parametros (escenario) validados
  API2  Autenticacion rota              -> algoritmo distinto, token sin campos, usuario desactivado
  API3  Exposicion de propiedades       -> la auditoria y las respuestas no llevan contrasenas ni hashes
  API4  Consumo de recursos sin limite  -> tamanos maximos, parametros fuera de rango
  API5  Autorizacion a nivel de funcion -> cada ruta sensible contra cada rol
  API8  Mala configuracion              -> CORS, rutas de archivos, errores internos, secretos en el repo

Ejecutar desde la raiz del proyecto:
    python -m pytest tests -v
"""
import json
import os
import re
import secrets
import subprocess
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from api.almacen import AlmacenMemoria, ahora
from api.config import RAIZ, Config
from api.seguridad import hashear

pytestmark = pytest.mark.skipif(
    not os.path.exists(os.path.join(RAIZ, "modelos", "artefactos", "modelo_recomendador.joblib")),
    reason="faltan modelos (ver INSTALACION.md)")


def minuto(m, **cambios):
    base = {"minuto": m, "solicitudes_por_min": 90, "latencia_media": 250.0, "latencia_p95": 520.0,
            "latencia_desv": 80.0, "tasa_error": 0.003, "longitud_cola": 0.1, "uso_conexiones_bd": 0.1, "es_quincena": 0}
    return {**base, **cambios}


@pytest.fixture(scope="module")
def e():
    from api.aplicacion import crear_app
    from api.servicio_modelos import ServicioModelos
    cfg = Config(jwt_secreto=secrets.token_urlsafe(48), max_intentos_login=5, ventana_intentos_s=300)
    almacen = AlmacenMemoria()
    claves = {}
    for usuario, rol in [("admin1", "admin"), ("oper1", "operador"), ("anal1", "analista"), ("baja1", "operador")]:
        claves[usuario] = "Pr-" + secrets.token_urlsafe(12) + "9a"   # contrasenas de prueba, solo en memoria
        almacen.crear_usuario({"usuario": usuario, "hash": hashear(claves[usuario]), "rol": rol,
                               "nombre": "", "activo": True, "creado": ahora()})
    app = crear_app(cfg=cfg, almacen=almacen, servicio=ServicioModelos())
    return {"c": TestClient(app), "cfg": cfg, "almacen": almacen, "claves": claves}


def entrar(e, usuario):
    r = e["c"].post("/auth/token", data={"username": usuario, "password": e["claves"][usuario]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def token_a_mano(cfg, algoritmo="HS256", clave=None, **campos):
    t = datetime.now(timezone.utc)
    datos = {"sub": "admin1", "rol": "admin", "iat": t, "exp": t + timedelta(minutes=5), **campos}
    datos = {k: v for k, v in datos.items() if v is not None}
    return jwt.encode(datos, clave or cfg.jwt_secreto, algorithm=algoritmo)


# ----------------------------------------------------------------------------- API2 autenticacion
def test_token_con_otro_algoritmo_se_rechaza(e):
    # Firmado con la clave correcta pero con HS512: el servidor solo acepta HS256
    t = token_a_mano(e["cfg"], algoritmo="HS512")
    assert e["c"].get("/usuarios/yo", headers={"Authorization": f"Bearer {t}"}).status_code == 401


@pytest.mark.parametrize("falta", ["exp", "iat", "rol", "sub"])
def test_token_sin_campos_obligatorios_se_rechaza(e, falta):
    t = token_a_mano(e["cfg"], **{falta: None})
    assert e["c"].get("/usuarios/yo", headers={"Authorization": f"Bearer {t}"}).status_code == 401


def test_token_de_usuario_inexistente_se_rechaza(e):
    t = token_a_mano(e["cfg"], sub="fantasma", rol="admin")
    assert e["c"].get("/usuarios/yo", headers={"Authorization": f"Bearer {t}"}).status_code == 401


def test_usuario_desactivado_pierde_el_acceso(e):
    cab = entrar(e, "baja1")
    assert e["c"].get("/usuarios/yo", headers=cab).status_code == 200
    e["almacen"].usuarios["baja1"]["activo"] = False
    # El token que ya tenia deja de servir y no puede volver a entrar
    assert e["c"].get("/usuarios/yo", headers=cab).status_code == 401
    r = e["c"].post("/auth/token", data={"username": "baja1", "password": e["claves"]["baja1"]})
    assert r.status_code == 401


def test_bloqueo_no_se_salta_cambiando_mayusculas(e):
    c = e["c"]
    e["almacen"].crear_usuario({"usuario": "objetivo", "hash": hashear("Correcta-123456"), "rol": "analista", "activo": True})
    for variante in ["objetivo", "OBJETIVO", "Objetivo", "oBjEtIvO", " objetivo "]:
        assert c.post("/auth/token", data={"username": variante, "password": "mala"}).status_code == 401
    assert c.post("/auth/token", data={"username": "objetivo", "password": "Correcta-123456"}).status_code == 429


# ----------------------------------------------------------------------------- API3 exposicion de datos
def test_auditoria_no_guarda_contrasenas_ni_tokens(e):
    c = e["c"]
    c.post("/auth/token", data={"username": "oper1", "password": "contrasena-equivocada-XYZ"})
    cab = entrar(e, "oper1")
    texto = json.dumps(e["almacen"].eventos, default=str)
    assert e["claves"]["oper1"] not in texto
    assert "contrasena-equivocada-XYZ" not in texto
    assert cab["Authorization"].split()[1] not in texto
    assert "$argon2" not in texto


def test_ninguna_respuesta_devuelve_hashes(e):
    c, ad = e["c"], entrar(e, "admin1")
    for ruta in ["/usuarios", "/usuarios/yo", "/auditoria", "/modelos"]:
        r = c.get(ruta, headers=ad)
        assert r.status_code == 200, ruta
        assert "$argon2" not in r.text and '"hash"' not in r.text, ruta


def test_openapi_no_expone_secretos(e):
    r = e["c"].get("/openapi.json")
    assert r.status_code == 200
    assert e["cfg"].jwt_secreto not in r.text and "JWT_SECRETO" not in r.text


# ----------------------------------------------------------------------------- API4 recursos
def test_limites_de_tamano(e):
    c, op = e["c"], entrar(e, "oper1")
    assert c.post("/prediccion", headers=op, json={"minutos": [minuto(m) for m in range(1441)]}).status_code == 422
    rec = {"inicio_incidente": 10, "minutos": [minuto(m) for m in range(121)]}
    assert c.post("/recomendacion", headers=op, json=rec).status_code == 422
    logs = [["ERROR api fallo"] * 600 for _ in range(10)]            # 6.000 lineas > 5.000
    rec = {"inicio_incidente": 10, "minutos": [minuto(m) for m in range(5, 16)], "lineas_log": logs}
    assert c.post("/recomendacion", headers=op, json=rec).status_code == 422


@pytest.mark.parametrize("valor", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_valores_no_finitos_se_rechazan(e, valor):
    # json.loads acepta NaN e Infinity; si pasaran, los modelos darian resultados sin sentido
    op = entrar(e, "oper1")
    cuerpo = json.dumps({"minutos": [minuto(m) for m in range(60)]})
    cuerpo = cuerpo.replace('"latencia_p95": 520.0', f'"latencia_p95": {valor}', 1)
    r = e["c"].post("/prediccion", headers={**op, "Content-Type": "application/json"}, content=cuerpo)
    assert r.status_code == 422, r.text
    assert r.json()["detail"][0]["loc"][-1] == "latencia_p95"


def test_error_de_validacion_no_repite_la_entrada(e):
    op = entrar(e, "oper1")
    secreto = "<script>alert(1)</script>" + "x" * 5000
    malo = [minuto(m) for m in range(60)]
    malo[3]["latencia_p95"] = secreto
    r = e["c"].post("/prediccion", headers=op, json={"minutos": malo})
    assert r.status_code == 422
    assert "<script>" not in r.text and len(r.text) < 2000


@pytest.mark.parametrize("ruta", ["/auditoria?limite=100000", "/auditoria?limite=0", "/auditoria?limite=abc",
                                  "/auditoria?usuario=" + "a" * 41])
def test_parametros_fuera_de_rango(e, ruta):
    assert e["c"].get(ruta, headers=entrar(e, "admin1")).status_code == 422


def test_cuerpo_que_no_es_json(e):
    op = entrar(e, "oper1")
    r = e["c"].post("/prediccion", headers={**op, "Content-Type": "application/json"}, content=b"{no es json")
    assert r.status_code == 422


# ----------------------------------------------------------------------------- API1 / API5 autorizacion
@pytest.mark.parametrize("esc", ["esc_1", "esc_00011", "esc_0001'%20OR%201=1", "..%2F..%2F.env", "esc_0001%00"])
def test_parametro_de_escenario_validado(e, esc):
    r = e["c"].get(f"/datos/escenarios/{esc}", headers=entrar(e, "anal1"))
    assert r.status_code in (404, 422), (esc, r.status_code)


MATRIZ = [  # (metodo, ruta, roles que SI pueden)
    ("GET", "/usuarios", {"admin"}),
    ("POST", "/usuarios", {"admin"}),
    ("GET", "/auditoria", {"admin"}),
    ("POST", "/prediccion", {"admin", "operador"}),
    ("POST", "/recomendacion", {"admin", "operador"}),
    ("GET", "/modelos", {"admin", "operador", "analista"}),
    ("GET", "/modelos/registro", {"admin", "operador", "analista"}),
    ("GET", "/datos/escenarios", {"admin", "operador", "analista"}),
]


@pytest.mark.parametrize("metodo,ruta,permitidos", MATRIZ)
def test_matriz_de_permisos(e, metodo, ruta, permitidos):
    c = e["c"]
    for usuario, rol in [("admin1", "admin"), ("oper1", "operador"), ("anal1", "analista")]:
        cab = entrar(e, usuario)
        r = c.request(metodo, ruta, headers=cab, json={} if metodo == "POST" else None)
        if rol in permitidos:
            assert r.status_code not in (401, 403), (ruta, rol, r.status_code)
        else:
            assert r.status_code == 403, (ruta, rol, r.status_code)
    # Sin token, siempre 401
    assert c.request(metodo, ruta, json={} if metodo == "POST" else None).status_code == 401


# ----------------------------------------------------------------------------- API8 configuracion
def test_cors_no_acepta_origenes_externos(e):
    c = e["c"]
    pre = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization"}
    malo = c.options("/prediccion", headers={"Origin": "https://atacante.example", **pre})
    assert malo.headers.get("access-control-allow-origin") not in ("*", "https://atacante.example")
    bueno = c.options("/prediccion", headers={"Origin": "http://localhost:8000", **pre})
    assert bueno.headers.get("access-control-allow-origin") == "http://localhost:8000"


@pytest.mark.parametrize("ruta", ["/tablero/../.env", "/tablero/%2e%2e/.env", "/tablero/..%2f.env",
                                  "/tablero/..%5c.env", "/tablero/../api/config.py"])
def test_tablero_no_sirve_archivos_fuera_de_su_carpeta(e, ruta):
    r = e["c"].get(ruta)
    assert "JWT_SECRETO" not in r.text and "MONGO_URI" not in r.text and "def cargar_config" not in r.text
    assert r.status_code in (404, 400, 403) or r.headers.get("content-type", "").startswith("text/html")


def test_error_interno_no_revela_detalles():
    from api.aplicacion import crear_app

    class ServicioQueFalla:
        version = {}

        def predecir(self, *a, **k):
            raise RuntimeError(r"C:\proyectos\gemelo-digital\secreto.txt contrasena=1234")

    cfg = Config(jwt_secreto=secrets.token_urlsafe(48))
    almacen = AlmacenMemoria()
    almacen.crear_usuario({"usuario": "oper1", "hash": hashear("Clave-de-prueba-1"), "rol": "operador", "activo": True})
    c = TestClient(crear_app(cfg=cfg, almacen=almacen, servicio=ServicioQueFalla()), raise_server_exceptions=False)
    t = c.post("/auth/token", data={"username": "oper1", "password": "Clave-de-prueba-1"}).json()["access_token"]
    r = c.post("/prediccion", headers={"Authorization": f"Bearer {t}"}, json={"minutos": [minuto(m) for m in range(60)]})
    assert r.status_code == 500
    assert r.json() == {"detail": "Error interno"}
    assert "secreto" not in r.text and "Traceback" not in r.text


def test_cabeceras_de_seguridad_en_todas_las_respuestas(e):
    c = e["c"]
    for r in [c.get("/salud"), c.get("/usuarios/yo"), c.get("/tablero/"), c.get("/no-existe")]:
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "DENY"
        assert r.headers["Referrer-Policy"] == "no-referrer"


def test_no_hay_secretos_en_el_repositorio():
    # .env debe estar ignorado por git y ningun archivo versionado debe traer una clave JWT o una contrasena
    ignorado = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=RAIZ).returncode == 0
    assert ignorado, ".env no esta en .gitignore"
    archivos = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True).stdout.split()
    patron = re.compile(r"^\s*(JWT_SECRETO|TABLERO_CONTRASENA)\s*=\s*[A-Za-z0-9_\-]{12,}\s*$|BEGIN (RSA )?PRIVATE KEY")
    sospechosos = []
    for a in archivos:
        if not a.endswith((".py", ".md", ".json", ".txt", ".ps1", ".js", ".html", ".css", ".toml", ".yml", ".yaml")):
            continue
        with open(os.path.join(RAIZ, a), encoding="utf-8", errors="ignore") as fh:
            for n, linea in enumerate(fh, 1):
                if patron.search(linea):
                    sospechosos.append(f"{a}:{n}")
    assert not sospechosos, sospechosos
