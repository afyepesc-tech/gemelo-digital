"""Agrega al .env la clave secreta con la que la API firma los tokens JWT (solo si no existe).

Uso (desde la raiz del proyecto):
    python -m scripts.configurar_api

La clave se genera al azar con `secrets` (64 caracteres) y se escribe en ASCII, sin BOM, para que
python-dotenv la lea bien en Windows. El .env esta en .gitignore: la clave nunca se sube a GitHub.
"""
import os
import secrets

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = os.path.join(RAIZ, ".env")


def main():
    lineas = []
    if os.path.exists(ENV):
        with open(ENV, encoding="utf-8-sig") as fh:
            lineas = fh.read().splitlines()
    if any(l.startswith("JWT_SECRETO=") and len(l) > len("JWT_SECRETO=") + 31 for l in lineas):
        print("El .env ya tiene JWT_SECRETO. No se cambia (cambiarla invalida los tokens vigentes).")
        return
    lineas = [l for l in lineas if not l.startswith("JWT_SECRETO=")]
    lineas.append(f"JWT_SECRETO={secrets.token_urlsafe(48)}")
    if not any(l.startswith("JWT_MINUTOS=") for l in lineas):
        lineas.append("JWT_MINUTOS=30")
    with open(ENV, "w", encoding="ascii", newline="\n") as fh:
        fh.write("\n".join(lineas) + "\n")
    print(f"Listo: JWT_SECRETO agregado a {ENV}")


if __name__ == "__main__":
    main()
