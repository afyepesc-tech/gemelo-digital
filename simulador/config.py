"""Parametros del gemelo digital de la plataforma de pagos.

Todos los tiempos estan en milisegundos salvo que el nombre diga otra cosa.
Son valores iniciales; se ajustan en la calibracion (paso 2.4).
"""

SEGUNDOS_DIA = 86_400

PARAMS_BASE = {
    # --- Demanda ---
    "tasa_pico_por_min": 120,          # solicitudes por minuto en la hora mas alta de un dia normal
    # Multiplicador por hora del dia (0 a 23). 1.0 = nivel de referencia.
    "perfil_horario": [
        0.25, 0.20, 0.15, 0.15, 0.20, 0.30,   # 00-05 madrugada
        0.50, 0.75, 0.95, 1.00, 1.00, 1.05,   # 06-11 manana
        1.25, 1.30, 1.10, 1.00, 1.00, 1.05,   # 12-17 almuerzo y tarde
        1.10, 1.20, 1.15, 0.90, 0.60, 0.40,   # 18-23 noche
    ],
    "factor_quincena": 1.8,            # en dias de pago la demanda casi se duplica
    "dias_quincena": [1, 15, 16, 30],  # dias del mes con alta demanda
    "variacion_diaria": 0.10,          # +-10 % de variacion aleatoria entre dias

    # --- Mezcla de operaciones ---
    "mezcla_operaciones": {
        "autorizar_pago": 0.70,
        "consultar_estado": 0.25,
        "reembolso": 0.05,
    },

    # --- Capacidad de la plataforma ---
    "workers_api": 2,                  # solicitudes que la API atiende en paralelo
    "conexiones_bd": 3,                # tamano del pool de conexiones a la base de datos

    # --- Tiempos de servicio (media en ms) ---
    "tiempo_app_ms": {"autorizar_pago": 40, "consultar_estado": 20, "reembolso": 50},
    "tiempo_bd_ms": {"autorizar_pago": 80, "consultar_estado": 30, "reembolso": 100},
    "tiempo_pasarela_ms": 180,         # llamada al banco (solo autorizar y reembolso)
    "cv_tiempos": 0.5,                 # coeficiente de variacion de los tiempos (lognormal)

    # --- Errores normales ---
    "prob_error_pasarela": 0.002,      # 0,2 % de fallas del banco en condiciones normales
    "prob_rechazo_negocio": 0.02,      # 2 % de pagos rechazados por el banco (fondos, tarjeta) -> 402, no es error del servidor
    "timeout_pasarela_s": 3.0,         # si el banco tarda mas, se responde 504
    "espera_max_bd_s": 2.0,            # si no hay conexion libre en este tiempo, se responde 503
    "espera_max_api_s": 5.0,           # si ningun worker la toma en este tiempo, la solicitud se abandona (503)

    # --- Monitoreo ---
    "intervalo_monitor_s": 5,          # cada cuanto se mide la cola y el uso del pool
}
