"""Esquemas de entrada y salida (pydantic). Todo lo que entra se valida: tipos, rangos y tamanos."""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Rol = Literal["admin", "operador", "analista"]
# Campos desconocidos -> error 422. Tampoco se aceptan NaN ni infinitos: json.loads los deja pasar,
# las restricciones ge/le no los frenan y terminaban en un error 500 (hallazgo de las pruebas del hito 7.5).
_ESTRICTO = ConfigDict(extra="forbid", allow_inf_nan=False)


def normalizar_usuario(usuario):
    """Los nombres de usuario no distinguen mayusculas: 'Admin_1' y 'admin_1' son la misma cuenta.
    Se guardan y se buscan siempre en minuscula (asi tampoco se pueden crear dos cuentas que se vean iguales)."""
    return usuario.strip().lower() if isinstance(usuario, str) else usuario


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expira_en_min: int
    rol: Rol


class UsuarioNuevo(BaseModel):
    model_config = _ESTRICTO
    usuario: str = Field(min_length=3, max_length=40, pattern=r"^[a-z0-9_.-]+$")
    contrasena: str = Field(min_length=12, max_length=128)
    rol: Rol
    nombre: str = Field(default="", max_length=80)

    @field_validator("usuario", mode="before")
    @classmethod
    def usuario_en_minuscula(cls, v):
        return normalizar_usuario(v)

    @field_validator("contrasena")
    @classmethod
    def contrasena_fuerte(cls, v):
        tipos = [any(c.islower() for c in v), any(c.isupper() for c in v), any(c.isdigit() for c in v),
                 any(not c.isalnum() for c in v)]
        if sum(tipos) < 3:
            raise ValueError("la contrasena debe combinar al menos 3 de: minusculas, mayusculas, numeros, simbolos")
        return v


class UsuarioPublico(BaseModel):
    usuario: str
    rol: Rol
    nombre: str = ""
    activo: bool = True


class Minuto(BaseModel):
    """Telemetria agregada de un minuto, igual a la tabla oro.telemetria_minuto."""
    model_config = _ESTRICTO
    minuto: int = Field(ge=0, le=10_000_000, description="minuto desde el inicio del dia 1")
    solicitudes_por_min: int = Field(ge=0, le=1_000_000)
    latencia_media: float = Field(ge=0, le=600_000, description="ms")
    latencia_p95: float = Field(ge=0, le=600_000, description="ms")
    latencia_desv: float = Field(ge=0, le=600_000, description="ms")
    tasa_error: float = Field(ge=0, le=1)
    longitud_cola: float = Field(ge=0, le=1_000_000)
    uso_conexiones_bd: float = Field(ge=0, le=1)
    es_quincena: int = Field(ge=0, le=1)


def _consecutivos(minutos):
    m = [x.minuto for x in minutos]
    if any(b - a != 1 for a, b in zip(m, m[1:])):
        raise ValueError("los minutos deben venir ordenados y consecutivos, sin huecos")
    return minutos


class SolicitudPrediccion(BaseModel):
    model_config = _ESTRICTO
    servicio: str = Field(default="pagos", min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    minutos: list[Minuto] = Field(min_length=15, max_length=1440,
                                  description="historia reciente; se predice el ULTIMO minuto (se recomiendan 60)")

    @field_validator("minutos")
    @classmethod
    def minutos_consecutivos(cls, v):
        return _consecutivos(v)


class Prediccion(BaseModel):
    servicio: str
    minuto: int
    estado: Literal["normal", "riesgo", "incidente"]
    deteccion: dict
    anticipacion: dict
    anomalia: dict
    umbral_fijo: dict
    advertencias: list[str] = []
    version_modelos: dict


class SolicitudRecomendacion(BaseModel):
    model_config = _ESTRICTO
    servicio: str = Field(default="pagos", min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    inicio_incidente: int = Field(ge=0, description="minuto en que empezo el incidente")
    minutos: list[Minuto] = Field(min_length=1, max_length=120,
                                  description="desde 5 minutos antes del inicio hasta hoy (se usan hasta 3 del incidente)")
    lineas_log: Optional[list[list[str]]] = Field(default=None, max_length=10,
                                                  description="lineas WARN/ERROR, una lista por minuto del incidente")

    @field_validator("minutos")
    @classmethod
    def minutos_consecutivos(cls, v):
        return _consecutivos(v)

    @field_validator("lineas_log")
    @classmethod
    def limitar_logs(cls, v):
        if v is None:
            return v
        if sum(len(m) for m in v) > 5000:
            raise ValueError("maximo 5000 lineas de log")
        if any(len(l) > 2000 for m in v for l in m):
            raise ValueError("cada linea de log puede tener maximo 2000 caracteres")
        return v

    @model_validator(mode="after")
    def incidente_dentro(self):
        ms = [m.minuto for m in self.minutos]
        if not (ms[0] <= self.inicio_incidente <= ms[-1]):
            raise ValueError("inicio_incidente debe estar dentro de los minutos enviados")
        return self


class Recomendacion(BaseModel):
    servicio: str
    minutos_observados: int
    codigo_runbook: str
    tipo_recomendado: str
    tipo_probable: str
    accion: str
    pasos: list[str]
    responsable: str
    prioridad: str
    confianza: float
    novedad: bool
    distancia_vecino: float
    fuentes: dict
    explicacion: list[str]
    vecinos: list[dict]
    advertencias: list[str] = []
