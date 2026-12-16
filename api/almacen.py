"""Donde se guardan los usuarios y la auditoria.

En produccion es MongoDB (colecciones `usuarios` y `auditoria`). Para las pruebas automaticas
hay una version en memoria con la misma interfaz, asi las pruebas no tocan la base real.
"""
from datetime import datetime, timezone


class AlmacenMemoria:
    def __init__(self):
        self.usuarios, self.eventos = {}, []

    def buscar_usuario(self, usuario):
        return self.usuarios.get(usuario)

    def crear_usuario(self, doc):
        if doc["usuario"] in self.usuarios:
            return False
        self.usuarios[doc["usuario"]] = dict(doc)
        return True

    def listar_usuarios(self):
        return list(self.usuarios.values())

    def hay_usuarios(self):
        return bool(self.usuarios)

    def auditar(self, evento):
        self.eventos.append(dict(evento))

    def leer_auditoria(self, limite=100, usuario=None):
        ev = [e for e in self.eventos if usuario is None or e.get("usuario") == usuario]
        return list(reversed(ev))[:limite]


class AlmacenMongo:
    def __init__(self, uri, nombre_db):
        from pymongo import ASCENDING, DESCENDING, MongoClient
        self.db = MongoClient(uri, serverSelectionTimeoutMS=3000)[nombre_db]
        self.db.usuarios.create_index([("usuario", ASCENDING)], unique=True)
        self.db.auditoria.create_index([("fecha", DESCENDING)])
        self.db.auditoria.create_index([("usuario", ASCENDING), ("fecha", DESCENDING)])

    def buscar_usuario(self, usuario):
        return self.db.usuarios.find_one({"usuario": usuario}, {"_id": 0})

    def crear_usuario(self, doc):
        from pymongo.errors import DuplicateKeyError
        try:
            self.db.usuarios.insert_one(dict(doc))
            return True
        except DuplicateKeyError:
            return False

    def listar_usuarios(self):
        return list(self.db.usuarios.find({}, {"_id": 0, "hash": 0}))

    def hay_usuarios(self):
        return self.db.usuarios.find_one({}, {"_id": 1}) is not None

    def auditar(self, evento):
        self.db.auditoria.insert_one(dict(evento))

    def leer_auditoria(self, limite=100, usuario=None):
        filtro = {"usuario": usuario} if usuario else {}
        return list(self.db.auditoria.find(filtro, {"_id": 0}).sort("fecha", -1).limit(limite))


def ahora():
    return datetime.now(timezone.utc)
