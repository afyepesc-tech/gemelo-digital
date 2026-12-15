"""Evaluación del pronóstico para pequeños negocios (paso V4).

La validación interna de ventas/negocio.py sirve para ELEGIR el método de cada categoría, así que no vale
como medida final. Aquí se guardan ventanas que el sistema no ve: se corta la historia, el sistema elige y
pronostica con lo que queda, y se compara con lo que de verdad se vendió (como el conjunto de prueba del
Monitoreo).

  A. Ejemplo simulado de una tienda de barrio (ventas diarias): 6 ventanas de 14 días, una de ellas en
     Navidad, y comparación de los efectos estimados con los verdaderos.
  B. Datos reales: las 6 tiendas tipo C de Kaggle (las más pequeñas) tratadas como si cada una subiera su
     archivo semanal con sus 30 departamentos que más venden: 3 ventanas de 4 semanas al final.

Uso (desde la raíz del proyecto):
    python -m ventas.evaluar_negocio
Salida: ventas/resultados/v4_negocio.json y docs/evidencias/V4_01 a V4_03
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
from ventas.negocio import (EFECTOS, METODOS, NOMBRES_METODO, _calendarios, factores_calendario,
                            pronosticar_negocio, series, wape)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EV = os.path.join(RAIZ, "docs", "evidencias")
VENTANAS_EJEMPLO = ["2025-12-15", "2026-03-30", "2026-06-15", "2026-08-03", "2026-10-05", "2026-11-17"]
COLORES = {"sistema": "#1baf7a", "ingenuo": "#eb6834", "media": "#8c8c8c", "holt_winters": "#2a78d6",
           "calendario": "#7c3aed", "real": "#2b2b2b"}


def evaluar_ventana(df, frec, inicio, h):
    """Corta en `inicio`, elige y pronostica con la historia anterior y compara con los h períodos reales."""
    inicio = pd.Timestamp(inicio)
    hist = df[df["fecha"] < inicio]
    t_real = series(df, frec)
    t_real = t_real[(t_real.index >= inicio)].iloc[:h]
    r = pronosticar_negocio(hist, frec, h)
    t_hist = series(hist, frec)
    cal_hist, cal_todo, fut = _calendarios(t_hist.index, frec, h)
    cal_fut = cal_todo.iloc[len(t_hist):]
    real_total = t_real.sum(axis=1).to_numpy()
    por_cat_real = {c: t_real[c].to_numpy() if c in t_real else np.zeros(h) for c in t_hist.columns}
    sistema_cat = {d["categoria"]: np.array(d["pronostico"]) for d in r["categorias_detalle"]}
    # Cada método fijo para todas las categorías (se calcula una sola vez)
    metodo_cat = {m: {c: np.clip(METODOS[m](t_hist[c], frec, h, cal=cal_hist, cal_fut=cal_fut), 0, None)
                      for c in t_hist.columns} for m in METODOS}
    pred = {"sistema": np.array(r["pronostico"]["total"]), **{m: sum(metodo_cat[m].values()) for m in METODOS}}

    # WAPE sumando categorías (lo que le importa al dueño: cada categoría, no solo el total)
    def wape_cats(preds_cat):
        err = sum(np.abs(por_cat_real[c] - preds_cat[c]).sum() for c in por_cat_real)
        return float(err / sum(np.abs(v).sum() for v in por_cat_real.values()))
    return {"inicio": str(inicio.date()), "fechas": [str(x.date()) for x in t_real.index],
            "real": real_total.tolist(), "pred": {k: v.tolist() for k, v in pred.items()},
            "wape_total": {k: wape(real_total, v) for k, v in pred.items()},
            "wape_categorias": {"sistema": wape_cats(sistema_cat), **{m: wape_cats(metodo_cat[m]) for m in METODOS}},
            "elegidos": {d["categoria"]: d["metodo"] for d in r["categorias_detalle"]}}


def resumir(ventanas):
    claves = ventanas[0]["wape_categorias"].keys()
    return {k: float(np.mean([v["wape_categorias"][k] for v in ventanas])) for k in claves}


def parte_a():
    df = ej.generar().assign(tienda="1", festivo=False)
    ventanas = [evaluar_ventana(df, "D", f, 14) for f in VENTANAS_EJEMPLO]
    # Efectos estimados (con toda la historia) frente a los verdaderos
    t = series(df, "D")
    cal_hist, _, _ = _calendarios(t.index, "D", 14)
    efectos = []
    for c in t.columns:
        est = factores_calendario(t[c], "D", cal_hist)
        for e in EFECTOS:
            efectos.append({"categoria": c, "efecto": e, "real": ej.EFECTOS_REALES[e][c],
                            "estimado": round(est[e]["factor"], 4), "periodos": est[e]["periodos"]})
    err = [abs(x["estimado"] - x["real"]) for x in efectos]
    return {"ventanas": ventanas, "promedio": resumir(ventanas), "efectos": efectos,
            "error_medio_efectos": float(np.mean(err)), "error_maximo_efectos": float(np.max(err))}


def _una_tienda(z, tnd, inicios):
    top = z.groupby("categoria")["ventas"].sum().nlargest(30).index
    z = z[z["categoria"].isin(top)].assign(tienda=str(tnd))
    z = z.assign(fecha=z["fecha"] - pd.to_timedelta(z["fecha"].dt.day_of_week, unit="D"))  # semana desde el lunes
    vent = [evaluar_ventana(z, "W", i - pd.to_timedelta(i.day_of_week, unit="D"), 4) for i in inicios]
    return str(tnd), {"ventanas": vent, "promedio": resumir(vent)}


def parte_b():
    v = pd.read_parquet(os.path.join(RAIZ, "datos", "lake", "plata", "ventas_semanal.parquet"))
    ti = pd.read_parquet(os.path.join(RAIZ, "datos", "lake", "plata", "ventas_tiendas.parquet"))
    tiendas = sorted(ti.loc[ti["tipo"] == "C", "tienda"].astype(int))
    ultima = v["fecha"].max()
    inicios = [ultima - pd.Timedelta(weeks=4 * k - 1) for k in (3, 2, 1)]
    from joblib import Parallel, delayed
    trabajos = [delayed(_una_tienda)(v[v["tienda"] == tnd], tnd, inicios) for tnd in tiendas]
    out = dict(Parallel(n_jobs=min(6, len(tiendas)))(trabajos))
    prom = {k: float(np.mean([x["promedio"][k] for x in out.values()])) for k in next(iter(out.values()))["promedio"]}
    elegidos = pd.Series([m for x in out.values() for w in x["ventanas"] for m in w["elegidos"].values()]).value_counts()
    return {"tiendas": out, "promedio": prom, "elegidos": elegidos.to_dict()}


def figuras(a, b):
    # V4_01: la ventana de Navidad del ejemplo
    w = a["ventanas"][0]
    x = pd.to_datetime(w["fechas"])
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.plot(x, np.array(w["real"]) / 1e6, color=COLORES["real"], lw=2, label="real")
    ax.plot(x, np.array(w["pred"]["sistema"]) / 1e6, color=COLORES["sistema"], lw=2.2,
            label=f"sistema (elige por categoría) · error {w['wape_categorias']['sistema']:.1%}")
    ax.plot(x, np.array(w["pred"]["ingenuo"]) / 1e6, color=COLORES["ingenuo"], lw=1.4, ls="--",
            label=f"igual que la semana pasada · {w['wape_categorias']['ingenuo']:.1%}")
    ax.plot(x, np.array(w["pred"]["holt_winters"]) / 1e6, color=COLORES["holt_winters"], lw=1.2, ls=":",
            label=f"Holt-Winters · {w['wape_categorias']['holt_winters']:.1%}")
    ax.set_ylabel("millones de pesos por día")
    ax.set_title("Tienda de barrio (simulada): pronóstico del 15 al 28 de diciembre de 2025, sin ver esos días", fontsize=10)
    ax.legend(fontsize=8)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V4_01_negocio_navidad.png"), dpi=130)
    plt.close(fig)

    # V4_02: efectos estimados frente a verdaderos
    e = pd.DataFrame(a["efectos"])
    fig, ax = plt.subplots(figsize=(6.4, 5.4))
    marcas = dict(zip(EFECTOS, "osD^v"))
    for ef, g in e.groupby("efecto"):
        ax.scatter(g["real"], g["estimado"], marker=marcas[ef], s=46, label=EFECTOS[ef].split(" (")[0])
    lim = [0.75, 1.55]
    ax.plot(lim, lim, color="#999", lw=1, ls="--")
    ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_xlabel("efecto verdadero (puesto en la simulación)")
    ax.set_ylabel("efecto estimado con la historia")
    ax.set_title(f"Efectos del calendario colombiano: error medio {a['error_medio_efectos']:.3f}", fontsize=10)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V4_02_efectos_calendario.png"), dpi=130)
    plt.close(fig)

    # V4_03: tiendas tipo C de Kaggle
    claves = ["sistema", "ingenuo", "media", "holt_winters", "calendario"]
    nombres = {"sistema": "sistema", **{k: NOMBRES_METODO[k] for k in METODOS}}
    tiendas = list(b["tiendas"])
    xx = np.arange(len(tiendas))
    fig, ax = plt.subplots(figsize=(10, 4.2))
    for i, k in enumerate(claves):
        ax.bar(xx + (i - 2) * 0.16, [b["tiendas"][t]["promedio"][k] for t in tiendas], 0.16,
               color=COLORES[k], label=nombres[k])
    ax.set_xticks(xx, [f"Tienda {t}" for t in tiendas])
    ax.set_ylabel("WAPE (3 ventanas de 4 semanas)")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_title("Datos reales: tiendas tipo C de Kaggle tratadas como pequeños negocios (30 departamentos cada una)", fontsize=10)
    ax.legend(fontsize=8, ncol=3)
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V4_03_tiendas_pequenas.png"), dpi=130)
    plt.close(fig)


def main():
    t0 = time.time()
    a = parte_a()
    print("A. Ejemplo simulado (WAPE promedio de 6 ventanas de 14 días, por categoría):")
    for k, v in a["promedio"].items():
        print(f"   {k:14s} {v:.3f}")
    print(f"   efectos: error medio {a['error_medio_efectos']:.3f}, máximo {a['error_maximo_efectos']:.3f}")
    for w in a["ventanas"]:
        print(f"   ventana {w['inicio']}: sistema {w['wape_categorias']['sistema']:.3f} · ingenuo {w['wape_categorias']['ingenuo']:.3f} · elegidos {w['elegidos']}")
    b = parte_b()
    print("B. Tiendas tipo C de Kaggle (WAPE promedio de 3 ventanas de 4 semanas, por departamento):")
    for k, v in b["promedio"].items():
        print(f"   {k:14s} {v:.3f}")
    for t, x in b["tiendas"].items():
        print(f"   tienda {t}: " + " · ".join(f"{k} {v:.3f}" for k, v in x["promedio"].items()))
    print("   métodos elegidos:", b["elegidos"])
    figuras(a, b)
    salida = {"metodo": ("Ventanas que el sistema no ve: se corta la historia, el sistema elige el método de cada "
                         "categoría con su validación interna y pronostica; WAPE = suma |error| / suma de ventas, "
                         "sumando categorías."),
              "ejemplo_simulado": a, "tiendas_tipo_c": b, "segundos": round(time.time() - t0, 1)}
    with open(os.path.join(RAIZ, "ventas", "resultados", "v4_negocio.json"), "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False, indent=1)
    print(f"Guardado: ventas/resultados/v4_negocio.json y figuras V4_01 a V4_03 ({salida['segundos']} s)")


if __name__ == "__main__":
    main()
