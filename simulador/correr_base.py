"""Paso 2.1: corre el simulador SIN fallas para validar el trafico normal.

Uso (desde la raiz del proyecto):
    python -m simulador.correr_base
    python -m simulador.correr_base --dias 2 --dia-inicio 14 --semilla 42
"""
import argparse
import os
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from simulador.agregacion import a_ventanas, resumen
from simulador.plataforma import PlataformaPagos


def graficar(v, ruta):
    horas = v["minuto"] / 60
    fig, ejes = plt.subplots(3, 1, figsize=(12, 9), sharex=True)

    ejes[0].plot(horas, v["solicitudes_por_min"], lw=0.7, color="#2b6cb0")
    ejes[0].set_ylabel("Solicitudes / min")
    ejes[0].set_title("Simulacion base sin fallas: trafico, latencia y saturacion")

    ejes[1].plot(horas, v["latencia_p95"], lw=0.7, color="#2f855a", label="Latencia p95")
    ejes[1].axhline(800, color="#c53030", ls="--", lw=1, label="SLO 800 ms")
    ejes[1].set_ylabel("ms")
    ejes[1].legend(loc="upper left")

    ejes[2].plot(horas, 100 * v["uso_conexiones_bd"], lw=0.7, color="#b7791f")
    ejes[2].set_ylabel("Uso pool BD (%)")
    ejes[2].set_xlabel("Horas simuladas")

    for dia in range(1, int(horas.max() // 24) + 1):
        for ax in ejes:
            ax.axvline(24 * dia, color="gray", lw=0.6, ls=":")
    quincena = v[v["es_quincena"] == 1]
    if len(quincena):
        for ax in ejes:
            ax.axvspan(quincena["minuto"].min() / 60, (quincena["minuto"].max() + 1) / 60,
                       color="#fefcbf", alpha=0.5, label="_")
        ejes[0].text(quincena["minuto"].min() / 60 + 0.3, ejes[0].get_ylim()[1] * 0.9,
                     "Dia de quincena", fontsize=9)

    fig.tight_layout()
    fig.savefig(ruta, dpi=120)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=2)
    ap.add_argument("--dia-inicio", type=int, default=14, help="dia del mes en que empieza la simulacion")
    ap.add_argument("--semilla", type=int, default=42)
    args = ap.parse_args()

    inicio = time.time()
    plataforma = PlataformaPagos("base_001", semilla=args.semilla, dias=args.dias, dia_inicio=args.dia_inicio)
    df_sol, df_mon = plataforma.simular()
    ventanas = a_ventanas(df_sol, df_mon, plataforma)
    duracion = time.time() - inicio

    os.makedirs("datos", exist_ok=True)
    os.makedirs(os.path.join("docs", "evidencias"), exist_ok=True)
    ventanas.to_csv(os.path.join("datos", "ventanas_base.csv"), index=False)
    graficar(ventanas, os.path.join("docs", "evidencias", "F2_01_simulacion_base.png"))

    print("=" * 60)
    print(f" SIMULACION BASE  |  dias: {args.dias}  semilla: {args.semilla}  dia inicio: {args.dia_inicio}")
    print("=" * 60)
    for k, val in resumen(df_sol, ventanas).items():
        print(f" {k:<36} {val}")
    print("-" * 60)
    print(" Promedio por tipo de dia:")
    print(ventanas.groupby("es_quincena")[["solicitudes_por_min", "latencia_p95", "uso_conexiones_bd"]]
          .mean().round(2).rename(index={0: "normal", 1: "quincena"}).to_string())
    print("-" * 60)
    print(f" Tiempo de ejecucion: {duracion:.1f} s")
    print(" Archivos: datos/ventanas_base.csv  |  docs/evidencias/F2_01_simulacion_base.png")


if __name__ == "__main__":
    main()
