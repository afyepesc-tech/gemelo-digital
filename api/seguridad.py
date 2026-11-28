"""Seguridad: contrasenas con argon2, tokens JWT, roles y limite de intentos de login."""
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# argon2id con los parametros por defecto de argon2-cffi (recomendados por OWASP)
_hasher = PasswordHasher()
# Hash de relleno: si el usuario no existe igual se verifica algo, para que el tiempo de
# respuesta no revele que usuarios existen.
_HASH_FALSO = _hasher.hash("contrasena-de-relleno-que-nunca-coincide")


def hashear(contrasena):
    return _hasher.hash(contrasena)


def verificar(hash_guardado, contrasena):
    try:
        return _hasher.verify(hash_guardado or _HASH_FALSO, contrasena) and hash_guardado is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def crear_token(cfg, usuario, rol):
    ahora = datetime.now(timezone.utc)
    datos = {"sub": usuario, "rol": rol, "iat": ahora, "exp": ahora + timedelta(minutes=cfg.jwt_minutos),
             "jti": uuid.uuid4().hex}
    return jwt.encode(datos, cfg.jwt_secreto, algorithm=cfg.jwt_algoritmo)


def leer_token(cfg, token):
    """Devuelve el contenido del token o lanza jwt.InvalidTokenError (firma mala, vencido, etc.)."""
    return jwt.decode(token, cfg.jwt_secreto, algorithms=[cfg.jwt_algoritmo],
                      options={"require": ["sub", "rol", "exp", "iat"]})


class LimiteIntentos:
    """Bloquea temporalmente un usuario + IP despues de varios intentos fallidos (fuerza bruta)."""

    def __init__(self, maximo, ventana_s):
        self.maximo, self.ventana_s = maximo, ventana_s
        self.fallos = defaultdict(deque)

    def _limpiar(self, clave):
        q, limite = self.fallos[clave], time.monotonic() - self.ventana_s
        while q and q[0] < limite:
            q.popleft()
        return q

    def bloqueado(self, clave):
        return len(self._limpiar(clave)) >= self.maximo

    def fallo(self, clave):
        self._limpiar(clave).append(time.monotonic())

    def exito(self, clave):
        self.fallos.pop(clave, None)
