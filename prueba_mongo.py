from pymongo import MongoClient
from datetime import datetime

cliente = MongoClient("mongodb://localhost:27017", serverSelectionTimeoutMS=3000)
db = cliente["gemelo_digital"]

db.prueba.insert_one({"mensaje": "conexion exitosa", "fecha": datetime.now()})
print("Version del servidor:", cliente.server_info()["version"])
print("Documento leido:", db.prueba.find_one({}, {"_id": 0}))
