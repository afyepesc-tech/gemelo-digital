"""Linea de tiempo de un incidente para el postmortem (Hito 7.5).

Reconstruye minuto a minuto lo que vio el sistema alrededor de una falla: telemetria, probabilidades de
deteccion y anticipacion, puntaje de LOF, alerta del umbral fijo y la recomendacion del runbook a los
1, 2 y 3 minutos. Usa los mismos modelos y reglas que la API (api/servicio_modelos.py y api/tablero_datos.py).

Uso (desde la raiz del proyecto):
    python -m scripts.linea_tiempo_incidente esc_0015 2
Salida: modelos/resultados/h7_postmortem_<esc>_<falla>.json y docs/evidencias/H7_06_linea_tiempo_incidente.png
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from api.servicio_modelos import ServicioModelos
from api.tablero_datos import DatosTablero
from modelos.metricas import SEGUIDAS_ANOMALIA, alertas
from modelos.recomendador import sintomas

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANTES, DESPUES = 20, 10


def hhmm(minuto):
    return f"{int(minuto) // 60 % 24:02d}:{int(minuto) % 60:02d}"


def main(esc, id_falla):
    servicio = ServicioModelos()
    tab = DatosTablero(servicio)
    r = tab.escenario(esc)
    inc = next(i for i in r["incidentes"] if i["id_falla"] == id_falla)
    ini, fin = inc["inicio"], inc["fin"]

    serie = pd.DataFrame(r["serie"]).set_index("minuto")
    tel = pd.read_parquet(os.path.join(RAIZ, "datos", "lake", "oro", "telemetria_minuto.parquet"))
    tel = tel[tel["id_simulacion"] == esc].sort_values("minuto").set_index("minuto")

    # LOF con la misma regla que la API (2 minutos seguidos)
    lof = servicio.m["modelo_lof"]
    p_lof = -lof["modelo"].score_samples(servicio.escalador.transform(tel[lof["variables"]]))
    tmp = tel.reset_index().assign(id_simulacion=esc)
    a_lof = alertas(tmp, p_lof >= lof["umbral"], SEGUIDAS_ANOMALIA)
    serie["lof"], serie["alerta_lof"] = p_lof, a_lof.astype(int)
    serie["cola"] = tel["longitud_cola"]
    serie["latencia_media"] = tel["latencia_media"]

    # Recomendacion a los 1, 2 y 3 minutos del inicio
    rec = servicio.m["modelo_recomendador"]["recomendador"]
    recomendaciones = {}
    for m in (1, 2, 3):
        s = sintomas(tel, ini, minutos=m)
        o = rec.recomendar(s)
        recomendaciones[m] = {k: o[k] for k in ("codigo_runbook", "tipo_recomendado", "confianza", "novedad")}

    ventana = serie.loc[ini - ANTES: fin + DESPUES]
    def primera(col):
        """Comienzo de la racha de alertas que cubre el incidente (puede empezar antes de los 5 minutos previos)."""
        m = next((int(m) for m, v in ventana[col].items() if v and ini - 5 <= m <= fin), None)
        while m is not None and m - 1 in ventana.index and ventana.at[m - 1, col]:
            m -= 1
        return m
    eventos = {
        "inicio_falla": ini, "fin_falla": fin,
        "primera_alerta_modelo": primera("alerta_modelo"),
        "primera_alerta_lof": primera("alerta_lof"),
        "primera_alerta_umbral_fijo": primera("alerta_umbral"),
        "primera_deteccion": next((int(m) for m, v in ventana["p_det"].items()
                                   if v >= r["umbrales"]["deteccion"] and ini - 5 <= m <= fin), None),
        "primer_minuto_p95_sobre_800": next((int(m) for m, v in ventana["p95"].items() if v > 800 and ini <= m <= fin), None),
        "max_p95_ms": float(ventana.loc[ini:fin, "p95"].max()),
        "max_uso_pool": float(ventana.loc[ini:fin, "pool"].max()),
        "max_cola": float(ventana.loc[ini:fin, "cola"].max()),
        "max_tasa_error": float(ventana.loc[ini:fin, "error"].max()),
        "minutos_p95_sobre_800": int((ventana.loc[ini:fin, "p95"] > 800).sum()),
        "solicitudes_media_incidente": float(ventana.loc[ini:fin, "solicitudes"].mean()),
    }
    print(f"{esc} falla {id_falla} ({inc['tipo']}) {hhmm(ini)}-{hhmm(fin)}, {inc['duracion_min']} min")
    for k, v in eventos.items():
        extra = f" ({hhmm(v)})" if isinstance(v, int) and k != "minutos_p95_sobre_800" else ""
        print(f"  {k}: {v}{extra}")
    print("  recomendaciones:", recomendaciones)
    print("  SLIs del dia:", r["slis"])

    # Figura
    fig, ax = plt.subplots(4, 1, figsize=(11, 9), sharex=True, gridspec_kw={"height_ratios": [2, 2, 2, 1.2]})
    x = ventana.index
    for a in ax:
        a.axvspan(ini, fin, color="#fca5a5", alpha=0.35, lw=0)
    ax[0].plot(x, ventana["p95"], color="#1d4ed8", label="latencia p95 (ms)")
    ax[0].plot(x, ventana["latencia_media"], color="#60a5fa", label="latencia media (ms)")
    ax[0].axhline(800, color="#b91c1c", ls="--", lw=1, label="límite del umbral fijo (800 ms)")
    ax[0].set_ylabel("ms"); ax[0].legend(fontsize=8, loc="upper left")
    ax[1].plot(x, ventana["pool"], color="#7c3aed", label="uso del pool de la BD")
    ax2 = ax[1].twinx()
    ax2.plot(x, ventana["cola"], color="#ea580c", label="cola de la API")
    ax[1].set_ylabel("uso del pool"); ax2.set_ylabel("solicitudes en cola")
    ax[1].legend(fontsize=8, loc="upper left"); ax2.legend(fontsize=8, loc="upper right")
    ax[2].plot(x, ventana["p_det"], color="#15803d", label="prob. detección")
    ax[2].plot(x, ventana["p_ant"], color="#ca8a04", label="prob. anticipación (5 min)")
    ax[2].axhline(r["umbrales"]["deteccion"], color="#15803d", ls=":", lw=1)
    ax[2].set_ylim(-0.03, 1.03); ax[2].set_ylabel("probabilidad"); ax[2].legend(fontsize=8, loc="upper left")
    carriles = [("incidente", "incidente real", "#dc2626"), ("alerta_modelo", "modelo", "#15803d"),
                ("alerta_lof", "LOF (2 min)", "#7c3aed"), ("alerta_umbral", "umbral fijo", "#1d4ed8")]
    for j, (col, nombre, color) in enumerate(carriles):
        on = ventana[col].astype(bool)
        ax[3].fill_between(x, j - 0.35, j + 0.35, where=on, color=color, step="mid")
    ax[3].set_yticks(range(len(carriles)), [c[1] for c in carriles], fontsize=8)
    ax[3].set_ylim(-0.6, len(carriles) - 0.4)
    ticks = list(range((x.min() // 10) * 10, x.max() + 1, 10))
    ax[3].set_xticks(ticks, [hhmm(t) for t in ticks], fontsize=8)
    ax[3].set_xlabel("hora del día")
    fig.suptitle(f"Línea de tiempo del incidente: {esc}, {inc['tipo']} en quincena, {hhmm(ini)}–{hhmm(fin)} "
                 f"(franja roja = incidente real)", fontsize=11)
    fig.tight_layout()
    ruta_fig = os.path.join(RAIZ, "docs", "evidencias", "H7_06_linea_tiempo_incidente.png")
    fig.savefig(ruta_fig, dpi=130, bbox_inches="tight")

    salida = {"escenario": esc, "id_falla": id_falla, "tipo": inc["tipo"], "grupo": r["grupo"], "conjunto": r["conjunto"],
              "slis_dia": r["slis"], "incidente_tablero": inc, "eventos": eventos,
              "eventos_hora": {k: hhmm(v) for k, v in eventos.items() if isinstance(v, int) and k != "minutos_p95_sobre_800"},
              "recomendacion_por_minuto": recomendaciones,
              "serie": {c: [None if pd.isna(v) else round(float(v), 4) for v in ventana[c]] for c in ventana.columns},
              "minutos": [int(m) for m in ventana.index]}
    ruta = os.path.join(RAIZ, "modelos", "resultados", f"h7_postmortem_{esc}_{id_falla}.json")
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False, indent=2)
    print(f"Guardado: {ruta} y {ruta_fig}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "esc_0015", int(sys.argv[2]) if len(sys.argv) > 2 else 2)
