"""Pruebas del primer inicio: crear el primer administrador desde el portal en un equipo nuevo."""
import secrets

import pytest
from fastapi.testclient import TestClient

from api.almacen import AlmacenMemoria, ahora
from api.config import Config
from api.seguridad import hashear


class ServicioVacio:
    version = {}


def app_con(almacen):
    from api.aplicacion import crear_app
    cfg = Config(jwt_secreto=secrets.token_urlsafe(48), max_intentos_login=5, ventana_intentos_s=300)
    return TestClient(crear_app(cfg=cfg, almacen=almacen, servicio=ServicioVacio(), ventas=object()))


def nuevo(usuario="dueno1", clave=None):
    return {"usuario": usuario, "contrasena": clave or ("Tienda-" + secrets.token_hex(4) + "X"), "rol": "admin", "nombre": "Dueño"}


def test_base_vacia_pide_primer_usuario_y_lo_crea():
    almacen = AlmacenMemoria()
    c = app_con(almacen)
    assert c.get("/auth/estado").json() == {"primer_inicio": True}
    datos = nuevo("Dueno1")
    r = c.post("/auth/primer-usuario", json=datos)
    assert r.status_code == 201, r.text
    assert r.json()["rol"] == "admin"
    u = almacen.buscar_usuario("dueno1")                      # se guarda en minúscula, como en el login
    assert u["rol"] == "admin" and u["hash"].startswith("$argon2id$") and datos["contrasena"] not in u["hash"]
    # El token sirve y el login normal también
    cab = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert c.get("/usuarios/yo", headers=cab).json()["usuario"] == "dueno1"
    assert c.post("/auth/token", data={"username": "dueno1", "password": datos["contrasena"]}).status_code == 200
    # Ya no hay primer inicio
    assert c.get("/auth/estado").json() == {"primer_inicio": False}
    assert c.post("/auth/primer-usuario", json=nuevo("otro1")).status_code == 409
    assert almacen.buscar_usuario("otro1") is None


def test_con_usuarios_no_se_puede_crear_otro_por_esta_ruta():
    almacen = AlmacenMemoria()
    almacen.crear_usuario({"usuario": "admin_1", "hash": hashear("Clave-existente-1"), "rol": "admin", "activo": True, "creado": ahora()})
    c = app_con(almacen)
    assert c.get("/auth/estado").json() == {"primer_inicio": False}
    assert c.post("/auth/primer-usuario", json=nuevo("intruso1")).status_code == 409
    assert [u["usuario"] for u in almacen.listar_usuarios()] == ["admin_1"]


@pytest.mark.parametrize("cambio", [{"contrasena": "corta"}, {"contrasena": "solominusculasperolarga"},
                                    {"usuario": "con espacio"}, {"rol": "root"}, {"es_admin": True}])
def test_valida_los_datos(cambio):
    c = app_con(AlmacenMemoria())
    assert c.post("/auth/primer-usuario", json={**nuevo(), **cambio}).status_code == 422


def test_solo_desde_el_mismo_equipo():
    from api.aplicacion import crear_app
    cfg = Config(jwt_secreto=secrets.token_urlsafe(48))
    app = crear_app(cfg=cfg, almacen=AlmacenMemoria(), servicio=ServicioVacio(), ventas=object())
    remoto = TestClient(app, client=("192.168.1.50", 50000))
    assert remoto.get("/auth/estado").json() == {"primer_inicio": False}
    assert remoto.post("/auth/primer-usuario", json=nuevo()).status_code == 403


def test_el_rol_siempre_es_admin():
    almacen = AlmacenMemoria()
    c = app_con(almacen)
    assert c.post("/auth/primer-usuario", json={**nuevo("ana1"), "rol": "analista"}).status_code == 201
    assert almacen.buscar_usuario("ana1")["rol"] == "admin"
