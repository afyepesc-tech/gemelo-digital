"""Paso 2.2: corre el simulador CON fallas inyectadas y genera las etiquetas.

Uso (desde la raiz del proyecto):
    python -m simulador.correr_fallas              -> escenario de demostracion con los 4 tipos de falla
    python -m simulador.correr_fallas --aleatorio  -> fallas programadas al azar
"""
import argparse
import os
import random
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from simulador.agregacion import a_ventanas, etiquetar, resumen, tabla_fallas
from simulador.fallas import CATALOGO, programar_fallas
from simulador.plataforma import PlataformaPagos

COLORES = {"latencia": "#e53e3e", "errores": "#805ad5", "saturacion": "#dd6b20", "lentitud_pasarela": "#319795"}


def falla(id_, tipo, dia, hora, minuto, duracion_min, precursor_min, severidad):
    inicio_s = ((dia * 24 + hora) * 60 + minuto) * 60
    return {"id_falla": id_, "tipo": tipo, "inicio_s": inicio_s,
            "fin_s": inicio_s + duracion_min * 60, "precursor_s": precursor_min * 60,
            "severidad": severidad}


# Escenario de demostracion: dia 0 normal (dia 14 del mes) y dia 1 de quincena (dia 15)
FALLAS_DEMO = [
    falla(1, "latencia",          0, 10,  0, 20, 8, 10.0),  # con precursor
    falla(2, "errores",           0, 15,  0, 15, 0, 0.15),  # abrupta
    falla(3, "saturacion",        0, 19, 30, 25, 6, 3),     # con precursor
    falla(4, "lentitud_pasarela", 1, 12, 30, 15, 5, 7.0),   # tipo "no visto", en quincena
    falla(5, "latencia",          1, 17,  0, 10, 0, 6.0),   # leve y abrupta, en quincena
]


def sombrear(ax, fallas):
    for f in fallas:
        ini, fin, pre = f["inicio_s"] / 3600, f["fin_s"] / 3600, f["precursor_s"] / 3600
        ax.axvspan(ini, fin, color=COLORES[f["tipo"]], alpha=0.25, lw=0)
        if pre > 0:
            ax.axvspan(ini - pre, ini, color=COLORES[f["tipo"]], alpha=0.08, lw=0, hatch="//")


def grafico_general(v, fallas, ruta):
    h = v["minuto"] / 60
    fig, ejes = plt.subplots(4, 1, figsize=(13, 11), sharex=True)
    ejes[0].plot(h, v["solicitudes_por_min"], lw=0.6, color="#2b6cb0"); ejes[0].set_ylabel("Solicitudes/min")
    ejes[1].plot(h, v["latencia_p95"], lw=0.6, color="#2f855a"); ejes[1].axhline(800, color="red", ls="--", lw=1)
    ejes[1].set_ylabel("Latencia p95 (ms)"); ejes[1].set_yscale("log")
    ejes[2].plot(h, 100 * v["tasa_error"], lw=0.6, color="#6b46c1"); ejes[2].set_ylabel("Tasa de error (%)")
    ejes[3].plot(h, 100 * v["uso_conexiones_bd"], lw=0.6, color="#b7791f", label="Uso pool BD (%)")
    ejes[3].plot(h, v["longitud_cola"], lw=0.6, color="#4a5568", label="Cola API")
    ejes[3].set_ylabel("Saturacion"); ejes[3].set_xlabel("Horas simuladas"); ejes[3].legend(loc="upper left")
    for ax in ejes:
        sombrear(ax, fallas)
    leyenda = [Patch(color=c, alpha=0.4, label=f"{t}") for t, c in COLORES.items()]
    ejes[0].legend(handles=leyenda, loc="upper left", fontsize=8, ncol=4)
    ejes[0].set_title("Simulacion con fallas inyectadas (zona rayada = precursor, zona solida = incidente)")
    fig.tight_layout(); fig.savefig(ruta, dpi=120); plt.close(fig)


def grafico_zoom(v, fallas, ruta):
    """Un panel por falla: 20 min antes y 15 min despues, para ver como se comporta cada tipo."""
    n = len(fallas)
    fig, ejes = plt.subplots(n, 3, figsize=(14, 2.6 * n), squeeze=False)
    for i, f in enumerate(fallas):
        ini, fin = f["inicio_s"] / 60, f["fin_s"] / 60
        z = v[(v["minuto"] >= ini - 20) & (v["minuto"] <= fin + 15)]
        rel = z["minuto"] - ini
        for j, (col, nombre, esc) in enumerate([("latencia_p95", "p95 (ms)", 1),
                                                ("tasa_error", "error (%)", 100),
                                                ("uso_conexiones_bd", "pool BD (%)", 100)]):
            ax = ejes[i][j]
            ax.plot(rel, esc * z[col], color=COLORES[f["tipo"]], lw=1.2)
            ax.axvspan(0, fin - ini, color=COLORES[f["tipo"]], alpha=0.15)
            if f["precursor_s"]:
                ax.axvspan(-f["precursor_s"] / 60, 0, color=COLORES[f["tipo"]], alpha=0.07, hatch="//")
            if col == "latencia_p95":
                ax.axhline(800, color="red", ls="--", lw=0.8)
            ax.set_ylabel(nombre, fontsize=8); ax.tick_params(labelsize=7)
            if j == 0:
                ax.set_title(f"Falla {f['id_falla']}: {f['tipo']} (sev. {f['severidad']}, "
                             f"precursor {f['precursor_s'] // 60} min)", fontsize=9, loc="left")
            if i == n - 1:
                ax.set_xlabel("minutos respecto al inicio del incidente", fontsize=8)
    fig.tight_layout(); fig.savefig(ruta, dpi=110); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=2)
    ap.add_argument("--dia-inicio", type=int, default=14)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--aleatorio", action="store_true", help="programar fallas al azar en vez de la demo")
    args = ap.parse_args()

    if args.aleatorio:
        fallas = programar_fallas(random.Random(args.semilla + 1000), args.dias)
    else:
        fallas = [f for f in FALLAS_DEMO if f["fin_s"] <= args.dias * 86400]

    t0 = time.time()
    plataforma = PlataformaPagos("fallas_001", semilla=args.semilla, dias=args.dias,
                                 dia_inicio=args.dia_inicio, fallas=fallas)
    df_sol, df_mon = plataforma.simular()
    v = etiquetar(a_ventanas(df_sol, df_mon, plataforma), fallas)
    cat = tabla_fallas(fallas, plataforma.id_simulacion)
    duracion = time.time() - t0

    os.makedirs("datos", exist_ok=True)
    os.makedirs(os.path.join("docs", "evidencias"), exist_ok=True)
    v.to_csv(os.path.join("datos", "ventanas_con_fallas.csv"), index=False)
    cat.to_csv(os.path.join("datos", "catalogo_fallas.csv"), index=False)
    grafico_general(v, fallas, os.path.join("docs", "evidencias", "F2_02_simulacion_fallas.png"))
    grafico_zoom(v, fallas, os.path.join("docs", "evidencias", "F2_03_detalle_fallas.png"))

    print("=" * 78)
    print(f" SIMULACION CON FALLAS | dias: {args.dias} semilla: {args.semilla} | fallas: {len(fallas)}")
    print("=" * 78)
    for k, val in resumen(df_sol, v).items():
        print(f" {k:<36} {val}")
    print("-" * 78)
    print(" Efecto de cada falla (valores maximos durante el incidente):")
    filas = []
    for f in fallas:
        z = v[v["id_falla"] == f["id_falla"]]
        filas.append({
            "id": f["id_falla"], "tipo": f["tipo"], "min": round((f["fin_s"] - f["inicio_s"]) / 60),
            "precursor": f["precursor_s"] // 60,
            "p95_max": round(z["latencia_p95"].max()), "error_max_%": round(100 * z["tasa_error"].max(), 1),
            "pool_max_%": round(100 * z["uso_conexiones_bd"].max()), "cola_max": round(z["longitud_cola"].max(), 1),
        })
    import pandas as pd
    print(pd.DataFrame(filas).to_string(index=False))
    print("-" * 78)
    print(" Etiquetas:")
    print(f"   minutos con incidente_actual = 1 : {int(v['incidente_actual'].sum())} "
          f"({100 * v['incidente_actual'].mean():.2f} %)")
    print(f"   minutos con incidente_5min   = 1 : {int(v['incidente_5min'].sum())} "
          f"({100 * v['incidente_5min'].mean():.2f} %)")
    print("   minutos por tipo de falla:")
    print(v["tipo_falla"].value_counts().to_string().replace("\n", "\n     ").rjust(0))
    print("-" * 78)
    print(f" Tiempo de ejecucion: {duracion:.1f} s")
    print(" Archivos: datos/ventanas_con_fallas.csv | datos/catalogo_fallas.csv")
    print("           docs/evidencias/F2_02_simulacion_fallas.png | F2_03_detalle_fallas.png")


if __name__ == "__main__":
    main()
