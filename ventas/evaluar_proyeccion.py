"""Evaluación de la proyección a 3 y 6 meses (paso V4b), con meses que el sistema no ve.

  A. Ejemplo simulado: con la historia hasta el 31 de diciembre de 2025 (un solo año) se proyecta de enero
     a junio de 2026 y se compara con lo "vendido" en la simulación.
  B. Datos reales: cada una de las 45 tiendas de Kaggle se trata como un negocio que sube su archivo semanal
     (30 departamentos que más venden + "Otras", igual que en el portal):
       prueba 1: historia hasta el 30 de diciembre de 2011 -> enero a junio de 2012 (primer semestre)
       prueba 2: historia hasta el 27 de abril de 2012 -> mayo a septiembre de 2012 (los datos terminan en octubre)

Uso (desde la raíz del proyecto):
    python -m ventas.evaluar_proyeccion
Salida: ventas/resultados/v4b_proyeccion.json y docs/evidencias/V4b_01 a V4b_03
"""
import json
import os
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ventas import ejemplo_negocio as ej
from ventas.negocio import preparar, series
from ventas.proyeccion import NOMBRES, _futuro, _mes_de, _por_mes, _proyectar_tabla, proyectar

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EV = os.path.join(RAIZ, "docs", "evidencias")
COLOR = {"real": "#2b2b2b", "A": "#eb6834", "B": "#8c8c8c", "C": "#2a78d6", "sistema": "#1baf7a"}
PRUEBAS = {"primer_semestre_2012": ("2011-12-30", 6), "mayo_septiembre_2012": ("2012-04-27", 5)}


def evaluar_corte(t, frec, corte, meses):
    """Proyecta con la historia hasta `corte` y compara los `meses` meses completos siguientes."""
    hist = t[t.index <= pd.Timestamp(corte)]
    r = proyectar(hist, frec, meses)
    futuras = _futuro(hist.index[-1], frec, meses)
    preds = _proyectar_tabla(hist, frec, futuras)
    preds["sistema"] = preds[r["metodo"]] if r.get("disponible") else None
    real = t[t.index.isin(futuras)].sum(axis=1)
    real_mes = _por_mes(real.index, real, frec)
    validos = [k for k in real_mes.index if k > _mes_de(hist.index[-1:], frec)[0]][:meses]
    real_mes = real_mes[validos]
    out = {"corte": str(pd.Timestamp(corte).date()), "metodo_elegido": r.get("metodo"), "validado": r.get("validado"),
           "rango_mensual": r.get("rango_mensual"), "meses": [str(k) for k in validos],
           "real": real_mes.tolist(), "pred": {}, "error_mensual": {}, "error_3": {}, "error_total": {}}
    for m, p in preds.items():
        if p is None:
            continue
        pm = _por_mes(futuras, p, frec)[validos]
        out["pred"][m] = pm.tolist()
        out["error_mensual"][m] = float(np.abs(pm - real_mes).sum() / real_mes.sum())
        out["error_3"][m] = float(abs(pm.iloc[:3].sum() / real_mes.iloc[:3].sum() - 1))
        out["error_total"][m] = float(abs(pm.sum() / real_mes.sum() - 1))
    if r.get("disponible"):
        tot = r["total_3"]
        out["dentro_del_rango_3"] = bool(tot["bajo"] <= real_mes.iloc[:3].sum() <= tot["alto"])
    return out


def parte_a():
    df = ej.generar().assign(tienda="1", festivo=False)
    return evaluar_corte(series(df, "D"), "D", "2025-12-31", 6)


def parte_b():
    v = pd.read_parquet(os.path.join(RAIZ, "datos", "lake", "plata", "ventas_semanal.parquet"))
    ti = pd.read_parquet(os.path.join(RAIZ, "datos", "lake", "plata", "ventas_tiendas.parquet")).set_index("tienda")
    tablas = {}
    for tnd, z in v.groupby("tienda"):
        df, frec, _ = preparar(z[["fecha", "categoria", "ventas"]].assign(tienda=str(tnd)), [])
        tablas[int(tnd)] = series(df, frec)
    res = {}
    for nombre, (corte, meses) in PRUEBAS.items():
        res[nombre] = {str(k): {**evaluar_corte(t, "W", corte, meses), "tipo": ti.loc[k, "tipo"]} for k, t in tablas.items()}
    # La cadena completa: suma de las proyecciones de las 45 tiendas
    cadena = {}
    for nombre, por_tienda in res.items():
        x = next(iter(por_tienda.values()))
        real = np.sum([t["real"] for t in por_tienda.values()], axis=0)
        cadena[nombre] = {"meses": x["meses"], "real": real.tolist(),
                          "pred": {m: np.sum([t["pred"][m] for t in por_tienda.values()], axis=0).tolist()
                                   for m in ("A", "B", "C", "sistema") if all(m in t["pred"] for t in por_tienda.values())}}
        cadena[nombre]["error_mensual"] = {m: float(np.abs(np.array(p) - real).sum() / real.sum())
                                           for m, p in cadena[nombre]["pred"].items()}
    resumen = {}
    for nombre, por_tienda in res.items():
        filas = []
        for k, t in por_tienda.items():
            for m in t["error_mensual"]:
                filas.append({"tienda": k, "tipo": t["tipo"], "metodo": m, "mensual": t["error_mensual"][m],
                              "tres": t["error_3"][m], "total": t["error_total"][m]})
        f = pd.DataFrame(filas)
        g = f.groupby("metodo")[["mensual", "tres", "total"]].median()
        resumen[nombre] = {
            "mediana_por_metodo": g.round(4).to_dict(orient="index"),
            "tipo_c_mediana": f[f["tipo"] == "C"].groupby("metodo")["mensual"].median().round(4).to_dict(),
            "elegidos": pd.Series([t["metodo_elegido"] for t in por_tienda.values()]).value_counts().to_dict(),
            "dentro_del_rango_3": float(np.mean([t.get("dentro_del_rango_3", False) for t in por_tienda.values()])),
            "sistema_gana_a_A": float(np.mean([t["error_mensual"]["sistema"] < t["error_mensual"]["A"] for t in por_tienda.values()])),
        }
    return {"tiendas": res, "cadena": cadena, "resumen": resumen}


def figuras(a, b):
    meses = [pd.Period(m).strftime("%b %Y") for m in a["meses"]]
    x = np.arange(len(meses))
    fig, ax = plt.subplots(figsize=(10, 4.4))
    ax.bar(x - 0.27, np.array(a["real"]) / 1e6, 0.27, color=COLOR["real"], label="real (simulado)")
    for i, m in enumerate([k for k in ("A", "C") if k in a["pred"]]):
        ax.bar(x + i * 0.27, np.array(a["pred"][m]) / 1e6, 0.27, color=COLOR[m],
               label=f"{NOMBRES[m]} · error mes a mes {a['error_mensual'][m]:.1%}")
    c = np.array(a["pred"]["C"]) / 1e6
    r = a["rango_mensual"] or 0.15
    ax.errorbar(x + 0.27, c, yerr=c * r, fmt="none", ecolor="#555", capsize=3, lw=1)
    ax.set_xticks(x, meses)
    ax.set_ylabel("millones de pesos")
    ax.set_title("Tienda de barrio (simulada): enero a junio de 2026 con la historia hasta diciembre de 2025 (rango ±15 %, sin validar)", fontsize=9.5)
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V4b_01_proyeccion_ejemplo.png"), dpi=130)
    plt.close(fig)

    fig, axs = plt.subplots(1, 2, figsize=(11, 4.4), sharey=True)
    titulos = {"primer_semestre_2012": "Enero a junio de 2012 (historia hasta dic. 2011)",
               "mayo_septiembre_2012": "Mayo a septiembre de 2012 (historia hasta abr. 2012)"}
    for ax, (nombre, por_tienda) in zip(axs, b["tiendas"].items()):
        metodos = ["A", "B", "C", "sistema"]
        datos = [[t["error_mensual"][m] for t in por_tienda.values() if m in t["error_mensual"]] for m in metodos]
        cajas = ax.boxplot(datos, tick_labels=["A año\nanterior", "B año anterior\n+ crecimiento", "C tendencia +\ncalendario", "en uso:\npromedio B y C"],
                           patch_artist=True, showfliers=True)
        for caja, m in zip(cajas["boxes"], metodos):
            caja.set_facecolor(COLOR[m]); caja.set_alpha(0.55)
        ax.set_title(titulos[nombre], fontsize=9.5)
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
        ax.tick_params(axis="x", labelsize=8)
    axs[0].set_ylabel("error mes a mes (WAPE) en cada una de las 45 tiendas")
    fig.suptitle("Datos reales de Kaggle: proyección mensual de cada tienda sin ver los meses proyectados", fontsize=10)
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V4b_02_proyeccion_kaggle.png"), dpi=130)
    plt.close(fig)

    cad = b["cadena"]["primer_semestre_2012"]
    meses = [pd.Period(m).strftime("%b") for m in cad["meses"]]
    x = np.arange(len(meses))
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(x, np.array(cad["real"]) / 1e6, "o-", color=COLOR["real"], lw=2, label="real")
    for m in ("A", "sistema"):
        ax.plot(x, np.array(cad["pred"][m]) / 1e6, "s--" if m == "A" else "^-", color=COLOR[m], lw=1.6,
                label=f"{'en uso: promedio de B y C' if m == 'sistema' else NOMBRES[m]} · {cad['error_mensual'][m]:.1%}")
    ax.set_xticks(x, meses)
    ax.set_ylabel("millones de dólares por mes")
    ax.set_title("Cadena de 45 tiendas: primer semestre de 2012 proyectado en diciembre de 2011 (suma de las tiendas)", fontsize=9.5)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V4b_03_proyeccion_cadena.png"), dpi=130)
    plt.close(fig)


def main():
    t0 = time.time()
    a = parte_a()
    print("A. Ejemplo simulado, enero a junio de 2026 (historia hasta diciembre de 2025):")
    print(f"   elegido {a['metodo_elegido']} · validado {a['validado']} · dentro del rango a 3 meses: {a.get('dentro_del_rango_3')}")
    for m in a["error_mensual"]:
        print(f"   {m:8s} mes a mes {a['error_mensual'][m]:.3f} · 3 meses {a['error_3'][m]:.3f} · 6 meses {a['error_total'][m]:.3f}")
    b = parte_b()
    for nombre, r in b["resumen"].items():
        print(f"B. {nombre}: mediana de las 45 tiendas")
        for m, e in r["mediana_por_metodo"].items():
            print(f"   {m:8s} mes a mes {e['mensual']:.3f} · 3 meses {e['tres']:.3f} · total {e['total']:.3f}")
        print(f"   tipo C (mes a mes): {r['tipo_c_mediana']} · elegidos {r['elegidos']}")
        print(f"   el sistema gana a A en {r['sistema_gana_a_A']:.0%} de las tiendas · real dentro del rango a 3 meses: {r['dentro_del_rango_3']:.0%}")
        print(f"   cadena completa (error mes a mes): {b['cadena'][nombre]['error_mensual']}")
    figuras(a, b)
    salida = {"metodo": "Meses que el sistema no ve; WAPE mes a mes = suma |error mensual| / suma de la venta real.",
              "ejemplo_simulado": a, "kaggle": b, "segundos": round(time.time() - t0, 1)}
    with open(os.path.join(RAIZ, "ventas", "resultados", "v4b_proyeccion.json"), "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False, indent=1)
    print(f"Guardado: ventas/resultados/v4b_proyeccion.json y figuras V4b_01 a V4b_03 ({salida['segundos']} s)")


if __name__ == "__main__":
    main()
