"""Crea un usuario de la API directamente en MongoDB (sirve para crear el primer administrador).

Uso (desde la raiz del proyecto, con MongoDB encendido):
    python -m scripts.crear_usuario <usuario> <rol> ["Nombre completo"]
    rol: admin | operador | analista

La contrasena se pide por teclado sin mostrarla y se guarda solo como hash argon2.
Reglas: minimo 12 caracteres y al menos 3 de: minusculas, mayusculas, numeros y simbolos.
"""
import getpass
import os
import sys

from dotenv import load_dotenv
from pydantic import ValidationError

from api.almacen import AlmacenMongo, ahora
from api.esquemas import UsuarioNuevo
from api.seguridad import hashear

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    usuario, rol = sys.argv[1], sys.argv[2]
    nombre = sys.argv[3] if len(sys.argv) > 3 else ""
    c1 = getpass.getpass("Contrasena: ")
    c2 = getpass.getpass("Repita la contrasena: ")
    if c1 != c2:
        sys.exit("Las contrasenas no coinciden.")
    try:
        nuevo = UsuarioNuevo(usuario=usuario, contrasena=c1, rol=rol, nombre=nombre)
    except ValidationError as e:
        sys.exit("Datos no validos:\n" + "\n".join(f"  - {x['loc'][0]}: {x['msg']}" for x in e.errors()))

    load_dotenv(os.path.join(RAIZ, ".env"))
    almacen = AlmacenMongo(os.getenv("MONGO_URI", "mongodb://localhost:27017"), os.getenv("MONGO_DB", "gemelo_digital"))
    ok = almacen.crear_usuario({"usuario": nuevo.usuario, "hash": hashear(nuevo.contrasena), "rol": nuevo.rol,
                                "nombre": nuevo.nombre, "activo": True, "creado": ahora()})
    almacen.auditar({"fecha": ahora(), "usuario": "consola", "rol": "admin", "metodo": "SCRIPT",
                     "ruta": "scripts/crear_usuario", "estado": 201 if ok else 409,
                     "detalle": {"usuario_creado": nuevo.usuario, "rol": nuevo.rol}})
    print(f"Usuario '{nuevo.usuario}' creado con rol {nuevo.rol}." if ok else f"El usuario '{nuevo.usuario}' ya existe.")


if __name__ == "__main__":
    main()
