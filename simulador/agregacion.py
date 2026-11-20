"""Convierte las solicitudes individuales en ventanas de 1 minuto."""
import numpy as np
import pandas as pd

from simulador.config import SEGUNDOS_DIA


def a_ventanas(df_sol, df_mon, plataforma):
    p = plataforma.p
    total_minutos = plataforma.dias * SEGUNDOS_DIA // 60

    sol = df_sol.copy()
    sol["minuto"] = (sol["t_llegada"] // 60).astype(int)
    sol["error_servidor"] = sol["codigo"] >= 500
    g = sol.groupby("minuto")

    v = pd.DataFrame({
        "solicitudes_por_min": g.size(),
        "latencia_media": g["latencia_ms"].mean(),
        "latencia_p95": g["latencia_ms"].quantile(0.95),
        "latencia_desv": g["latencia_ms"].std(),
        "tasa_error": g["error_servidor"].mean(),
    })

    # Exito de transacciones: pagos ok / pagos validos (se excluyen los rechazos del banco, 402)
    pagos = sol[(sol["operacion"] == "autorizar_pago") & (sol["codigo"] != 402)]
    v["exito_transacciones"] = pagos.groupby("minuto")["codigo"].apply(lambda c: (c == 200).mean())

    # Saturacion: promedio de las mediciones del monitor dentro de cada minuto
    mon = df_mon.copy()
    mon["minuto"] = (mon["t"] // 60).astype(int)
    gm = mon.groupby("minuto")
    v["longitud_cola"] = gm["cola_api"].mean()
    v["uso_conexiones_bd"] = gm["conexiones_en_uso"].mean() / p["conexiones_bd"]

    # Todos los minutos aparecen, aunque no hayan tenido solicitudes
    v = v.reindex(range(total_minutos))
    v.index.name = "minuto"
    v = v.reset_index()
    v["solicitudes_por_min"] = v["solicitudes_por_min"].fillna(0).astype(int)

    t = v["minuto"] * 60
    v["dia"] = (t // SEGUNDOS_DIA).astype(int)
    v["hora"] = ((t % SEGUNDOS_DIA) // 3600).astype(int)
    v["es_quincena"] = t.apply(plataforma.es_quincena).astype(int)
    v["id_simulacion"] = plataforma.id_simulacion

    columnas = [
        "id_simulacion", "minuto", "dia", "hora", "es_quincena",
        "solicitudes_por_min", "latencia_media", "latencia_p95", "latencia_desv",
        "tasa_error", "exito_transacciones", "longitud_cola", "uso_conexiones_bd",
    ]
    return v[columnas]


def resumen(df_sol, ventanas, slo_p95_ms=800):
    errores = (df_sol["codigo"] >= 500).mean()
    validos = df_sol[(df_sol["operacion"] == "autorizar_pago") & (df_sol["codigo"] != 402)]
    return {
        "solicitudes_totales": len(df_sol),
        "minutos_simulados": len(ventanas),
        "latencia_media_ms": round(df_sol["latencia_ms"].mean(), 1),
        "latencia_p95_ms": round(np.percentile(df_sol["latencia_ms"], 95), 1),
        "disponibilidad_pct": round(100 * (1 - errores), 3),
        "exito_transacciones_pct": round(100 * (validos["codigo"] == 200).mean(), 3),
        "minutos_cumplen_slo_latencia_pct": round(100 * (ventanas["latencia_p95"] <= slo_p95_ms).mean(), 2),
        "uso_maximo_conexiones_bd_pct": round(100 * ventanas["uso_conexiones_bd"].max(), 1),
    }


def etiquetar(ventanas, fallas, horizonte_min=5):
    """Agrega las etiquetas a partir de las fallas inyectadas (la 'verdad' del simulador).

    incidente_actual = 1 si la ventana esta dentro de una falla activa
    incidente_5min   = 1 si una falla empieza en los proximos `horizonte_min` minutos
                       (y la ventana todavia no esta en incidente)
    tipo_falla       = tipo de la falla activa, o 'ninguna'
    """
    v = ventanas.copy()
    v["incidente_actual"] = 0
    v["incidente_5min"] = 0
    v["tipo_falla"] = "ninguna"
    v["id_falla"] = 0
    m = v["minuto"]
    for f in fallas:
        ini = f["inicio_s"] / 60
        fin = f["fin_s"] / 60
        activa = (m + 1 > ini) & (m < fin)          # la ventana [m, m+1) toca la falla
        v.loc[activa, "incidente_actual"] = 1
        v.loc[activa, "tipo_falla"] = f["tipo"]
        v.loc[activa, "id_falla"] = f["id_falla"]
        previa = (m + 1 <= ini) & (m + 1 > ini - horizonte_min)
        v.loc[previa, "incidente_5min"] = 1
    v.loc[v["incidente_actual"] == 1, "incidente_5min"] = 0
    return v


def tabla_fallas(fallas, id_simulacion):
    """Catalogo de las fallas inyectadas en un escenario (sirve para medir el MTTD)."""
    filas = []
    for f in fallas:
        filas.append({
            "id_simulacion": id_simulacion,
            "id_falla": f["id_falla"],
            "tipo": f["tipo"],
            "inicio_min": round(f["inicio_s"] / 60, 2),
            "fin_min": round(f["fin_s"] / 60, 2),
            "duracion_min": round((f["fin_s"] - f["inicio_s"]) / 60, 2),
            "precursor_min": round(f["precursor_s"] / 60, 2),
            "severidad": f["severidad"],
        })
    return pd.DataFrame(filas)
