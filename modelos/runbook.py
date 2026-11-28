"""Runbook de la plataforma de pagos: una accion por tipo de falla.

Cada entrada dice que hacer cuando el recomendador identifica la causa de un incidente.
Las acciones salen de como se modelo cada falla en el simulador (simulador/fallas.py):
  - latencia:          la base de datos se pone lenta (consultas mas demoradas)
  - errores:           la pasarela del banco rechaza solicitudes (HTTP 502)
  - saturacion:        fuga de conexiones que agota el pool de la base de datos
  - lentitud_pasarela: el banco responde muy lento y aparecen timeouts (HTTP 504)
  - desconocido:       el incidente no se parece a nada conocido -> se escala
"""

RUNBOOK = {
    "latencia": {
        "codigo": "RB-01",
        "accion": "Revisar consultas lentas en la base de datos y desviar lecturas a la replica",
        "pasos": [
            "Abrir el panel de la BD y ordenar las consultas por tiempo promedio",
            "Cancelar las consultas que llevan mas de 30 s",
            "Activar la lectura desde la replica para consultas de saldo",
            "Si no baja en 5 min, escalar al DBA de turno",
        ],
        "responsable": "DBA de turno",
        "verificacion": "latencia p95 < 800 ms y cola de la API cerca de 0",
        "prioridad": "P2",
    },
    "errores": {
        "codigo": "RB-02",
        "accion": "Activar reintentos con espera y abrir caso con el banco (pasarela con errores 502)",
        "pasos": [
            "Confirmar en los logs que los errores vienen de la pasarela (status=502)",
            "Activar el circuit breaker con reintentos y espera exponencial",
            "Abrir caso con el proveedor del banco con los request_id afectados",
            "Avisar a soporte al cliente si la tasa de error pasa del 5 %",
        ],
        "responsable": "Equipo de integraciones",
        "verificacion": "tasa de error < 2 % durante 5 minutos",
        "prioridad": "P1",
    },
    "saturacion": {
        "codigo": "RB-03",
        "accion": "Liberar conexiones del pool de la BD y reiniciar el proceso que las retiene",
        "pasos": [
            "Listar las conexiones abiertas por proceso y ubicar la que no se libera",
            "Reiniciar el worker o proceso que tiene la fuga",
            "Subir temporalmente el tamano del pool si la cola sigue creciendo",
            "Registrar el hallazgo para corregir la fuga en el codigo",
        ],
        "responsable": "SRE de turno",
        "verificacion": "uso del pool < 50 % y latencia p95 < 800 ms",
        "prioridad": "P1",
    },
    "lentitud_pasarela": {
        "codigo": "RB-04",
        "accion": "Bajar el timeout hacia el banco, encolar pagos y conmutar al banco de respaldo",
        "pasos": [
            "Confirmar timeouts (504) hacia el banco en los logs",
            "Reducir el timeout para no bloquear a los workers de la API",
            "Encolar los pagos no urgentes para reprocesarlos",
            "Conmutar al banco de respaldo si la lentitud dura mas de 10 min",
        ],
        "responsable": "Equipo de integraciones",
        "verificacion": "latencia p95 < 800 ms y sin timeouts en 5 min",
        "prioridad": "P1",
    },
    "desconocido": {
        "codigo": "RB-00",
        "accion": "Incidente no reconocido: escalar al comandante de incidentes y diagnosticar a mano",
        "pasos": [
            "Declarar el incidente y abrir sala de guerra",
            "Revisar logs WARN/ERROR del periodo y los paneles de SLI",
            "Documentar sintomas y causa en el postmortem",
            "Agregar el incidente a la base del recomendador con su causa real",
        ],
        "responsable": "Comandante de incidentes",
        "verificacion": "causa identificada y SLO recuperado",
        "prioridad": "P1",
    },
}


def accion(tipo):
    """Devuelve la entrada del runbook para un tipo de falla (o la de 'desconocido')."""
    return RUNBOOK.get(tipo, RUNBOOK["desconocido"])
