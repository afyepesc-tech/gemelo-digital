"""Punto de entrada de la API.

    uvicorn api.main:app --host 127.0.0.1 --port 8000

Lee la configuracion del .env (JWT_SECRETO, MONGO_URI, MONGO_DB) y usa MongoDB para usuarios y auditoria.
"""
from api.aplicacion import crear_app

try:
    app = crear_app()
except RuntimeError as e:
    raise SystemExit(f"No se pudo iniciar la API: {e}")
