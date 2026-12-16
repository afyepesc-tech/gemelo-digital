"""Construccion de la API segura del gemelo digital (Hito 7.1).

Se separa de main.py para que las pruebas armen la app con un almacen en memoria.
Ejecutar (desde la raiz del proyecto, con el entorno virtual activo):
    uvicorn api.main:app --host 127.0.0.1 --port 8000
Documentacion interactiva: http://127.0.0.1:8000/docs

Roles:
  admin     crea usuarios, lee la auditoria y puede usar todo
  operador  pide predicciones y recomendaciones (el ingeniero de guardia)
  analista  solo consulta la informacion de los modelos
"""
import asyncio
import hashlib
import os
import time
from typing import Optional

import jwt
from fastapi import Depends, FastAPI, File, HTTPException, Path, Query, Request, UploadFile, status
from starlette.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles

from api import seguridad
from api.almacen import AlmacenMongo, ahora
from api.config import RAIZ, cargar_config
from api.esquemas import (Prediccion, Recomendacion, SolicitudPrediccion, SolicitudRecomendacion, Token,
                          UsuarioNuevo, UsuarioPublico, normalizar_usuario)
from api.servicio_modelos import ServicioModelos, a_python

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/token", auto_error=False)
CARPETA_TABLERO = os.path.join(RAIZ, "tablero")
# Politica de seguridad de contenido del tablero: solo scripts propios y Chart.js desde cdnjs
CSP_TABLERO = ("default-src 'self'; script-src 'self' https://cdnjs.cloudflare.com; style-src 'self'; "
               "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def crear_app(cfg=None, almacen=None, servicio=None, tablero=None, ventas=None):
    """Fabrica de la aplicacion. Las pruebas le pasan un almacen en memoria."""
    cfg = cfg or cargar_config()
    almacen = almacen or AlmacenMongo(cfg.mongo_uri, cfg.mongo_db)
    servicio = servicio or ServicioModelos()
    limite = seguridad.LimiteIntentos(cfg.max_intentos_login, cfg.ventana_intentos_s)
    estado_tablero = {"datos": tablero, "ventas": ventas}

    def datos_tablero():
        if estado_tablero["datos"] is None:
            try:
                from api.tablero_datos import DatosTablero
                estado_tablero["datos"] = DatosTablero(servicio)
            except FileNotFoundError:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "No estan las tablas oro del lake")
        return estado_tablero["datos"]

    def datos_ventas():
        if estado_tablero["ventas"] is None:
            try:
                from api.ventas_datos import DatosVentas
                estado_tablero["ventas"] = DatosVentas()
            except FileNotFoundError:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                                    "Faltan las tablas de ventas: ejecute python -m ventas.etl")
        return estado_tablero["ventas"]

    app = FastAPI(title="Mi Tienda Inteligente - API", version="1.0.0",
                  description="Mineria de datos para pronostico y alertas en pequenos negocios: monitoreo de incidentes "
                              "(gemelo digital de una plataforma de pagos), ventas de 45 tiendas y Mi negocio.")
    app.add_middleware(CORSMiddleware, allow_origins=list(cfg.origenes_cors), allow_methods=["GET", "POST"],
                       allow_headers=["Authorization", "Content-Type"])

    # ------------------------------------------------------------------ auditoria y cabeceras
    @app.middleware("http")
    async def auditoria(request: Request, call_next):
        t0 = time.perf_counter()
        request.state.usuario, request.state.rol, request.state.detalle = None, None, None
        respuesta = await call_next(request)
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["X-Frame-Options"] = "DENY"
        respuesta.headers["Referrer-Policy"] = "no-referrer"
        respuesta.headers["Cache-Control"] = "no-store"
        if request.url.path.startswith("/tablero"):
            respuesta.headers["Content-Security-Policy"] = CSP_TABLERO
        ruta = request.url.path
        if ruta not in ("/", "/salud", "/docs", "/openapi.json", "/favicon.ico") and not ruta.startswith("/tablero"):
            evento = {"fecha": ahora(), "usuario": request.state.usuario, "rol": request.state.rol,
                      "metodo": request.method, "ruta": request.url.path, "estado": respuesta.status_code,
                      "ip": request.client.host if request.client else None,
                      "duracion_ms": round((time.perf_counter() - t0) * 1000, 1)}
            if request.state.detalle:
                evento["detalle"] = request.state.detalle
            try:
                almacen.auditar(evento)
            except Exception:  # la auditoria no debe tumbar la API, pero se avisa en consola
                print("ADVERTENCIA: no se pudo guardar el evento de auditoria", evento)
        return respuesta

    # ------------------------------------------------------------------ autenticacion
    def usuario_actual(request: Request, token: Optional[str] = Depends(oauth2)):
        error = HTTPException(status.HTTP_401_UNAUTHORIZED, "Token ausente, invalido o vencido",
                              headers={"WWW-Authenticate": "Bearer"})
        if not token:
            raise error
        try:
            datos = seguridad.leer_token(cfg, token)
        except jwt.InvalidTokenError:
            raise error
        u = almacen.buscar_usuario(datos["sub"])
        if not u or not u.get("activo", True) or u["rol"] != datos["rol"]:
            raise error
        request.state.usuario, request.state.rol = u["usuario"], u["rol"]
        return u

    def requiere(*roles):
        def dependencia(u=Depends(usuario_actual)):
            if u["rol"] not in roles:
                raise HTTPException(status.HTTP_403_FORBIDDEN, f"Se requiere uno de estos roles: {', '.join(roles)}")
            return u
        return dependencia

    # ------------------------------------------------------------------ rutas
    @app.get("/salud", tags=["sistema"])
    def salud():
        return {"estado": "ok", "modelos": list(servicio.version)}

    @app.post("/auth/token", response_model=Token, tags=["autenticacion"])
    def login(request: Request, form: OAuth2PasswordRequestForm = Depends()):
        nombre = normalizar_usuario(form.username)   # 'Admin_1' entra como 'admin_1'
        clave = f"{nombre}|{request.client.host if request.client else '-'}"
        request.state.usuario = nombre[:40]
        if limite.bloqueado(clave):
            request.state.detalle = {"login": "bloqueado"}
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                "Demasiados intentos fallidos. Espere unos minutos.")
        u = almacen.buscar_usuario(nombre)
        if not seguridad.verificar(u["hash"] if u else None, form.password) or not u.get("activo", True):
            limite.fallo(clave)
            request.state.detalle = {"login": "fallido"}
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario o contrasena incorrectos",
                                headers={"WWW-Authenticate": "Bearer"})
        limite.exito(clave)
        request.state.rol, request.state.detalle = u["rol"], {"login": "exitoso"}
        return Token(access_token=seguridad.crear_token(cfg, u["usuario"], u["rol"]),
                     expira_en_min=cfg.jwt_minutos, rol=u["rol"])

    # ------------------------------------------------------------------ primer inicio
    # En un equipo nuevo (recién descargado de GitHub) la base no tiene usuarios. Para no depender de la
    # consola, el portal deja crear el PRIMER administrador, y solo mientras no exista ningún usuario y la
    # petición venga del mismo equipo. Cuando ya hay un usuario, la ruta responde 409 para siempre.
    LOCALES = {"127.0.0.1", "::1", "localhost", "testclient"}
    primer_inicio = asyncio.Lock()

    @app.get("/auth/estado", tags=["autenticacion"])
    def estado_autenticacion(request: Request):
        local = (request.client.host if request.client else "") in LOCALES
        return {"primer_inicio": (not almacen.hay_usuarios()) and local}

    @app.post("/auth/primer-usuario", response_model=Token, status_code=201, tags=["autenticacion"])
    async def crear_primer_usuario(nuevo: UsuarioNuevo, request: Request):
        if (request.client.host if request.client else "") not in LOCALES:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "El primer usuario solo se puede crear desde el mismo equipo")
        async with primer_inicio:                       # evita que dos pestañas creen dos administradores
            if almacen.hay_usuarios():
                raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un usuario: inicie sesión")
            doc = {"usuario": nuevo.usuario, "hash": seguridad.hashear(nuevo.contrasena), "rol": "admin",
                   "nombre": nuevo.nombre, "activo": True, "creado": ahora()}
            almacen.crear_usuario(doc)
        request.state.usuario, request.state.rol = nuevo.usuario, "admin"
        request.state.detalle = {"primer_usuario": nuevo.usuario}
        return Token(access_token=seguridad.crear_token(cfg, nuevo.usuario, "admin"), expira_en_min=cfg.jwt_minutos, rol="admin")

    @app.get("/usuarios/yo", response_model=UsuarioPublico, tags=["usuarios"])
    def yo(u=Depends(usuario_actual)):
        return UsuarioPublico(**{k: u.get(k) for k in ("usuario", "rol", "nombre", "activo") if u.get(k) is not None})

    @app.post("/usuarios", response_model=UsuarioPublico, status_code=201, tags=["usuarios"])
    def crear_usuario(nuevo: UsuarioNuevo, request: Request, _=Depends(requiere("admin"))):
        doc = {"usuario": nuevo.usuario, "hash": seguridad.hashear(nuevo.contrasena), "rol": nuevo.rol,
               "nombre": nuevo.nombre, "activo": True, "creado": ahora()}
        if not almacen.crear_usuario(doc):
            raise HTTPException(status.HTTP_409_CONFLICT, "El usuario ya existe")
        request.state.detalle = {"usuario_creado": nuevo.usuario, "rol": nuevo.rol}
        return UsuarioPublico(usuario=nuevo.usuario, rol=nuevo.rol, nombre=nuevo.nombre)

    @app.get("/usuarios", response_model=list[UsuarioPublico], tags=["usuarios"])
    def listar_usuarios(_=Depends(requiere("admin"))):
        return [UsuarioPublico(**{k: u.get(k) for k in ("usuario", "rol", "nombre", "activo") if u.get(k) is not None})
                for u in almacen.listar_usuarios()]

    @app.post("/prediccion", response_model=Prediccion, tags=["modelos"])
    def prediccion(sol: SolicitudPrediccion, request: Request, _=Depends(requiere("operador", "admin"))):
        r = a_python(servicio.predecir(sol.servicio, sol.minutos))
        request.state.detalle = {"servicio": sol.servicio, "minuto": r["minuto"], "estado": r["estado"],
                                 "p_deteccion": r["deteccion"]["probabilidad"],
                                 "p_anticipacion": r["anticipacion"]["probabilidad"],
                                 "version_modelos": r["version_modelos"]}
        return r

    @app.post("/recomendacion", response_model=Recomendacion, tags=["modelos"])
    def recomendacion(sol: SolicitudRecomendacion, request: Request, _=Depends(requiere("operador", "admin"))):
        try:
            r = a_python(servicio.recomendar(sol.servicio, sol.inicio_incidente, sol.minutos, sol.lineas_log))
        except ValueError as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e))
        request.state.detalle = {"servicio": sol.servicio, "inicio": sol.inicio_incidente,
                                 "runbook": r["codigo_runbook"], "novedad": r["novedad"], "confianza": r["confianza"]}
        return r

    @app.get("/modelos", tags=["modelos"])
    def modelos(_=Depends(requiere("analista", "operador", "admin"))):
        return servicio.informacion()

    @app.get("/modelos/registro", tags=["modelos"])
    def registro_modelos(_=Depends(requiere("analista", "operador", "admin"))):
        """Registro completo (MLOps): versiones, huellas, datos de entrenamiento, metricas e historial."""
        from modelos.registro import leer
        return leer()

    @app.get("/auditoria", tags=["auditoria"])
    def leer_auditoria(limite_eventos: int = Query(100, ge=1, le=1000, alias="limite"),
                       usuario: Optional[str] = Query(None, max_length=40), _=Depends(requiere("admin"))):
        return a_python(almacen.leer_auditoria(limite_eventos, usuario))

    @app.get("/datos/escenarios", tags=["tablero"])
    def escenarios(_=Depends(requiere("analista", "operador", "admin"))):
        return datos_tablero().escenarios()

    @app.get("/datos/escenarios/{esc}", tags=["tablero"])
    def escenario(request: Request, esc: str = Path(pattern=r"^esc_\d{4}$"),
                  _=Depends(requiere("analista", "operador", "admin"))):
        r = datos_tablero().escenario(esc)
        if r is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Escenario no encontrado")
        request.state.detalle = {"escenario": esc}
        return r

    # ------------------------------------------------------------------ modulo Ventas
    @app.get("/datos/ventas/opciones", tags=["ventas"])
    def ventas_opciones(_=Depends(requiere("analista", "operador", "admin"))):
        return datos_ventas().opciones()

    def ventas_filtradas(request, tienda, tipo, categoria):
        dv = datos_ventas()
        op = dv.opciones()
        if tienda is not None and tienda not in {t["tienda"] for t in op["tiendas"]}:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Tienda no encontrada")
        if tipo is not None and tipo not in op["tipos"]:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Tipo de tienda no encontrado")
        if categoria is not None and categoria not in op["categorias"]:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Categoria no encontrada")
        request.state.detalle = {"tienda": tienda, "tipo": tipo, "categoria": categoria}
        return dv

    @app.get("/datos/ventas/resumen", tags=["ventas"])
    def ventas_resumen(request: Request, tienda: Optional[int] = Query(None, ge=1, le=9999),
                       tipo: Optional[str] = Query(None, pattern=r"^[A-Z]$"),
                       categoria: Optional[str] = Query(None, min_length=1, max_length=60),
                       _=Depends(requiere("analista", "operador", "admin"))):
        return ventas_filtradas(request, tienda, tipo, categoria).resumen(tienda, tipo, categoria)

    @app.get("/datos/ventas/pronostico", tags=["ventas"])
    def ventas_pronostico(request: Request, tienda: Optional[int] = Query(None, ge=1, le=9999),
                          tipo: Optional[str] = Query(None, pattern=r"^[A-Z]$"),
                          categoria: Optional[str] = Query(None, min_length=1, max_length=60),
                          _=Depends(requiere("analista", "operador", "admin"))):
        """Pronostico de la semana siguiente y su validacion por cortes en el tiempo (Ventas 2)."""
        return ventas_filtradas(request, tienda, tipo, categoria).pronostico(tienda, tipo, categoria)

    @app.get("/datos/ventas/patrones", tags=["ventas"])
    def ventas_patrones(request: Request, tienda: Optional[int] = Query(None, ge=1, le=9999),
                        tipo: Optional[str] = Query(None, pattern=r"^[A-Z]$"),
                        categoria: Optional[str] = Query(None, min_length=1, max_length=60),
                        _=Depends(requiere("analista", "operador", "admin"))):
        """Semanas anormales, segmentos de tiendas y clasificacion ABC-XYZ (Ventas 3)."""
        return ventas_filtradas(request, tienda, tipo, categoria).patrones(tienda, tipo, categoria)

    # Pequenos negocios (Ventas 4): el usuario sube su propio CSV y recibe el pronostico.
    # El archivo se procesa en memoria y NO se guarda; en la auditoria solo queda su huella y su tamano.
    from ventas.negocio import LIMITE_BYTES
    analisis_en_curso = asyncio.Semaphore(2)    # como mucho 2 archivos a la vez (cada uno tarda unos segundos)

    # La "Tienda La Esquina" (simulada) se muestra sin subir nada: se calcula una vez y queda en memoria
    ejemplo = {"resultado": None, "candado": asyncio.Lock()}
    RUTA_EJEMPLO = os.path.join(RAIZ, "docs", "ejemplos", "tienda_la_esquina_simulada.csv")

    @app.get("/datos/ventas/negocio/ejemplo", tags=["ventas"])
    async def ventas_negocio_ejemplo(_=Depends(requiere("analista", "operador", "admin"))):
        """Pronostico y proyeccion de la Tienda La Esquina (datos simulados), sin subir archivos."""
        from ventas.negocio import analizar_archivo
        async with ejemplo["candado"]:
            if ejemplo["resultado"] is None:
                if not os.path.exists(RUTA_EJEMPLO):
                    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                                        "Falta el archivo de ejemplo: ejecute python -m ventas.ejemplo_tienda_esquina")
                with open(RUTA_EJEMPLO, "rb") as fh:
                    contenido = fh.read()
                r = await run_in_threadpool(analizar_archivo, contenido)
                ejemplo["resultado"] = {**r, "nombre_negocio": "Tienda La Esquina", "simulado": True}
        return ejemplo["resultado"]

    @app.post("/datos/ventas/negocio", tags=["ventas"])
    async def ventas_negocio(request: Request, archivo: UploadFile = File(...),
                             _=Depends(requiere("analista", "operador", "admin"))):
        """Pronostico de los proximos dias o semanas para un archivo propio en el formato minimo."""
        from ventas.formato import FormatoInvalido
        from ventas.negocio import analizar_archivo
        largo = request.headers.get("content-length")
        if largo and largo.isdigit() and int(largo) > LIMITE_BYTES + 64 * 1024:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "El archivo pesa mas de 5 MB")
        contenido = await archivo.read(LIMITE_BYTES + 1)
        if len(contenido) > LIMITE_BYTES:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "El archivo pesa mas de 5 MB")
        extension = os.path.splitext(archivo.filename or "")[1].lower()[:6]
        request.state.detalle = {"bytes": len(contenido), "extension": extension,
                                 "sha256": hashlib.sha256(contenido).hexdigest()[:16]}
        async with analisis_en_curso:
            try:
                r = await run_in_threadpool(analizar_archivo, contenido)
            except FormatoInvalido as e:
                request.state.detalle["error"] = str(e)[:200]
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e))
        request.state.detalle.update(frecuencia=r["frecuencia"], periodos=r["periodos"], categorias=r["categorias"])
        return r

    @app.get("/", include_in_schema=False)
    def inicio():
        return RedirectResponse("/tablero/")

    if os.path.isdir(CARPETA_TABLERO):
        app.mount("/tablero", StaticFiles(directory=CARPETA_TABLERO, html=True), name="tablero")

    @app.exception_handler(RequestValidationError)
    async def entrada_invalida(request: Request, exc: RequestValidationError):
        # Se dice que campo fallo y por que, pero no se repite el valor recibido: podria ser enorme, traer
        # datos sensibles o no ser serializable (NaN, infinito), lo que antes terminaba en un error 500.
        errores = [{"loc": list(x.get("loc", [])), "msg": x.get("msg", ""), "type": x.get("type", "")}
                   for x in exc.errors()[:20]]
        return JSONResponse(status_code=422, content={"detail": errores})

    @app.exception_handler(Exception)
    async def error_inesperado(request: Request, exc: Exception):
        # No se devuelve el detalle interno al cliente (podria revelar rutas o datos)
        print("ERROR no controlado:", repr(exc))
        return JSONResponse(status_code=500, content={"detail": "Error interno"})

    return app

