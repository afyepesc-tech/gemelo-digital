"""Configuracion de la API, leida del archivo .env (nunca se escriben secretos en el codigo)."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(RAIZ, ".env"))

ROLES = ("admin", "operador", "analista")


@dataclass(frozen=True)
class Config:
    jwt_secreto: str
    jwt_algoritmo: str = "HS256"
    jwt_minutos: int = 30
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "gemelo_digital"
    max_intentos_login: int = 5          # intentos fallidos permitidos...
    ventana_intentos_s: int = 300        # ...en esta ventana de tiempo (por usuario + IP)
    origenes_cors: tuple = ("http://localhost:8000", "http://127.0.0.1:8000")


def cargar_config():
    secreto = os.getenv("JWT_SECRETO", "")
    if len(secreto) < 32:
        raise RuntimeError("Falta JWT_SECRETO en el .env (minimo 32 caracteres). "
                           "Ejecute: python -m scripts.configurar_api")
    return Config(jwt_secreto=secreto,
                  jwt_minutos=int(os.getenv("JWT_MINUTOS", "30")),
                  mongo_uri=os.getenv("MONGO_URI", "mongodb://localhost:27017"),
                  mongo_db=os.getenv("MONGO_DB", "gemelo_digital"))
