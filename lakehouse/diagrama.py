"""Dibuja el diagrama de la arquitectura lakehouse (evidencia del hito 2).
Uso: python -m lakehouse.diagrama
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch


def caja(ax, x, y, w, h, titulo, texto, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.15",
                                fc=color, ec="#2d3748", lw=1.2))
    ax.text(x + w / 2, y + h - 0.32, titulo, ha="center", va="top", fontsize=11, weight="bold")
    ax.text(x + w / 2, y + h - 0.85, texto, ha="center", va="top", fontsize=8.2, linespacing=1.5)


def flecha(ax, x1, y1, x2, y2, txt=""):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", lw=1.6, color="#2d3748"))
    if txt:
        ax.text((x1 + x2) / 2, max(y1, y2) + 0.55, txt, ha="center", fontsize=8, style="italic", color="#4a5568")


def main():
    fig, ax = plt.subplots(figsize=(16, 6.4))
    ax.set_xlim(0, 20.4); ax.set_ylim(0, 8); ax.axis("off")

    caja(ax, 0.2, 4.4, 3.2, 3.2, "FUENTES", "Simulador SimPy\n-> MongoDB\n(telemetry, fallas,\nescenarios, request_logs)", "#e2e8f0")
    caja(ax, 0.2, 0.5, 3.2, 3.2, "", "NAB (GitHub)\nseries reales de\nAWS CloudWatch\n+ ventanas de anomalia", "#e2e8f0")
    caja(ax, 4.6, 0.5, 3.6, 7.1, "BRONCE", "Copia fiel de la fuente\nsin transformar\n\ntelemetry\nfallas\nescenarios\nrequest_logs\nnab_series\nnab_ventanas\n\nParquet", "#f6ad55")
    caja(ax, 9.4, 0.5, 3.6, 7.1, "PLATA", "Datos limpios y validados\n\ntipos de dato\nrangos validos\nduplicados\nnulos (imputacion)\nfechas reales\nmalla regular NAB\nhuecos e interpolacion\n\nParquet", "#cbd5e0")
    caja(ax, 14.2, 0.5, 3.6, 7.1, "ORO", "Tablas para analisis\ny modelos\n\ntelemetria_minuto\nincidentes\nkpi_slo_escenario\nnab_validacion\n\nParquet", "#f6e05e")
    ax.text(19.35, 6.0, "Notebooks\nEDA y modelos", ha="center", fontsize=9)
    ax.text(19.35, 4.0, "API FastAPI\ny tablero", ha="center", fontsize=9)
    ax.text(19.35, 2.0, "KPIs de SLO\n(vista BI)", ha="center", fontsize=9)

    flecha(ax, 3.4, 6.0, 4.6, 5.0, "Extraer y\ncargar (E-L)")
    flecha(ax, 3.4, 2.1, 4.6, 3.0)
    flecha(ax, 8.2, 4.05, 9.4, 4.05, "T")
    flecha(ax, 13.0, 4.05, 14.2, 4.05, "T")
    for y in (6.3, 4.3, 2.3):
        flecha(ax, 17.8, 4.05, 18.3, y)

    ax.text(10, 7.85, "Arquitectura lakehouse del proyecto: pipeline ELT con capas bronce, plata y oro",
            ha="center", fontsize=13, weight="bold")
    ax.text(10, 0.05, "Cada ejecucion registra un manifiesto (tablas, filas, huella SHA-256) y un reporte de calidad -> trazabilidad y gobernanza del dato",
            ha="center", fontsize=8.5, color="#4a5568")
    os.makedirs(os.path.join("docs", "evidencias"), exist_ok=True)
    salida = os.path.join("docs", "evidencias", "H2_01_arquitectura_lakehouse.png")
    fig.savefig(salida, dpi=130, bbox_inches="tight")
    print("Diagrama guardado en", salida)


if __name__ == "__main__":
    main()
