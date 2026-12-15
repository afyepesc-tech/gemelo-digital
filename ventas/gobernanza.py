"""Gobernanza del módulo Ventas (paso V5): desempeño por subgrupos y deriva de los datos.

1. Subgrupos (el "sesgo" que importa aquí): ¿el pronóstico de la semana siguiente (V2) se equivoca más en
   las tiendas pequeñas, en las semanas festivas o en temporada alta? Se usa la tabla de validación por
   cortes (oro/ventas_pronostico_validacion), con el error relativo WAPE = suma |error| / suma de la venta,
   y se compara el sistema combinado con la mejor regla ingenua de cada grupo.

2. Deriva (PSI, el mismo cálculo de modelos/deriva.py): cuánto se movieron los datos frente al primer año
   (5-feb-2010 a 28-ene-2011), en el segundo año, en 2012 y en un escenario hipotético de inflación
   (+6 % en precios) con 10 % más de demanda.

Uso (desde la raíz del proyecto):
    python -m ventas.gobernanza
Salida: ventas/resultados/v5_gobernanza.json y docs/evidencias/V5_01 y V5_02
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from modelos.deriva import LIMITES, nivel, psi

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORO = os.path.join(RAIZ, "datos", "lake", "oro")
PLATA = os.path.join(RAIZ, "datos", "lake", "plata")
EV = os.path.join(RAIZ, "docs", "evidencias")
REGLAS = ["ingenuo", "estacional", "media4"]
PERIODOS = {"referencia (año 1)": ("2010-02-05", "2011-01-28"), "año 2 (feb 2011 - ene 2012)": ("2011-02-04", "2012-01-27"),
            "2012 (feb - oct)": ("2012-02-03", "2012-10-26")}


def _wape(z, col):
    return float(np.abs(z["real"] - z[col]).sum() / np.abs(z["real"]).sum())


def subgrupos():
    v = pd.read_parquet(os.path.join(ORO, "ventas_pronostico_validacion.parquet"))
    v = v[~v["relleno"]]                       # solo semanas con venta real
    ti = pd.read_parquet(os.path.join(PLATA, "ventas_tiendas.parquet"))
    v = v.merge(ti[["tienda", "tipo", "tamano"]], on="tienda")
    v["tamano_grupo"] = pd.qcut(v["tamano"], 3, labels=["pequeñas", "medianas", "grandes"])
    v["semana"] = np.where(v["festivo"] > 0, "con festivo", "normal")
    v["temporada"] = np.where(v["temporada_alta"], "temporada alta", "resto del año")
    filas = []
    for dim in ["tipo", "tamano_grupo", "semana", "temporada", "corte"]:
        for g, z in v.groupby(dim, observed=True):
            reglas = {r: _wape(z, r) for r in REGLAS}
            mejor = min(reglas, key=reglas.get)
            comb = _wape(z, "combinado")
            filas.append({"dimension": dim, "grupo": str(g), "filas": int(len(z)), "tiendas": int(z["tienda"].nunique()),
                          "venta": float(z["real"].sum()), "error_combinado": comb, "mejor_regla": mejor,
                          "error_mejor_regla": reglas[mejor], "mejora": 1 - comb / reglas[mejor]})
    return pd.DataFrame(filas)


def variables_deriva(v):
    """Variables por tienda y semana, que es lo que ve el modelo: nivel, cambio y mezcla."""
    s = v.sort_values(["tienda", "categoria", "fecha"])
    t = s.groupby(["tienda", "fecha"]).agg(venta=("ventas", "sum"), series=("ventas", lambda x: int((x > 0).sum())),
                                           devoluciones=("ventas", lambda x: float((x < 0).mean())))
    t = t.reset_index().sort_values(["tienda", "fecha"])
    t["log_venta_tienda"] = np.log(t["venta"].clip(lower=1))
    t["cambio_semanal"] = np.log(t["venta"].clip(lower=1)).groupby(t["tienda"]).diff()
    s = s.assign(log_venta_serie=np.log1p(s["ventas"].clip(lower=0)))
    return t, s


def deriva():
    v = pd.read_parquet(os.path.join(PLATA, "ventas_semanal.parquet"))
    t, s = variables_deriva(v)

    def corte(df, a, b):
        return df[(df["fecha"] >= a) & (df["fecha"] <= b)]

    ref_t, ref_s = corte(t, *PERIODOS["referencia (año 1)"]), corte(s, *PERIODOS["referencia (año 1)"])
    conjuntos = {n: (corte(t, a, b), corte(s, a, b)) for n, (a, b) in PERIODOS.items() if not n.startswith("referencia")}
    # Escenario hipotético: precios +6 % (inflación) y 10 % más de demanda en 2012
    tt, ss = conjuntos["2012 (feb - oct)"]
    f = 1.06 * 1.10
    conjuntos["2012 + inflación 6 % y demanda +10 %"] = (
        tt.assign(log_venta_tienda=tt["log_venta_tienda"] + np.log(f)),
        ss.assign(log_venta_serie=np.log1p(ss["ventas"].clip(lower=0) * f)))
    variables = {"log_venta_tienda": "t", "cambio_semanal": "t", "series": "t", "devoluciones": "t", "log_venta_serie": "s"}
    tabla = {}
    for n, (ct, cs) in conjuntos.items():
        tabla[n] = {}
        for var, nivel_ in variables.items():
            r, a = (ref_t, ct) if nivel_ == "t" else (ref_s, cs)
            tabla[n][var] = psi(r[var].dropna(), a[var].dropna())
    return pd.DataFrame(tabla)


def figuras(sub, ps):
    nombres = {"tipo": "Tipo de tienda", "tamano_grupo": "Tamaño", "semana": "Semana", "temporada": "Temporada"}
    z = sub[sub["dimension"].isin(nombres)].copy()
    z["etiqueta"] = z.apply(lambda r: f"{nombres[r['dimension']]}: {('tipo ' + r['grupo']) if r['dimension'] == 'tipo' else r['grupo']}", axis=1)
    y = np.arange(len(z))
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(y - 0.2, z["error_combinado"], 0.4, color="#1baf7a", label="sistema combinado (en uso)")
    ax.barh(y + 0.2, z["error_mejor_regla"], 0.4, color="#eb6834", label="mejor regla ingenua del grupo")
    ax.set_yticks(y, z["etiqueta"])
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlabel("error relativo (WAPE) del pronóstico de la semana siguiente, 3 cortes de validación")
    ax.set_title("Pronóstico de Ventas por subgrupo: ¿funciona peor en algún tipo de tienda o de semana?", fontsize=10)
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V5_01_subgrupos_pronostico.png"), dpi=130)
    plt.close(fig)

    d = ps.T
    fig, ax = plt.subplots(figsize=(9, 3.8))
    im = ax.imshow(d.values, cmap="Blues", vmin=0, vmax=max(0.5, float(d.values.max())), aspect="auto")
    ax.set_xticks(range(d.shape[1]), d.columns, rotation=20, ha="right", fontsize=9)
    ax.set_yticks(range(d.shape[0]), d.index, fontsize=9)
    for i in range(d.shape[0]):
        for j in range(d.shape[1]):
            x = d.values[i, j]
            ax.text(j, i, f"{x:.2f}\n{nivel(x)}", ha="center", va="center", fontsize=8, color="white" if x > 0.3 else "#0b0b0b")
    ax.set_title(f"Deriva de los datos de Ventas (PSI) frente al primer año · < {LIMITES[0]:.2f} estable · > {LIMITES[1]:.2f} fuerte", fontsize=10)
    fig.colorbar(im, ax=ax, fraction=0.03)
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V5_02_deriva_ventas.png"), dpi=130)
    plt.close(fig)


def main():
    sub = subgrupos()
    print("Pronóstico por subgrupo (WAPE):")
    print(sub[["dimension", "grupo", "tiendas", "error_combinado", "mejor_regla", "error_mejor_regla", "mejora"]].round(4).to_string(index=False))
    ps = deriva()
    print("\nDeriva (PSI) frente al primer año:")
    print(ps.round(3).to_string())
    figuras(sub, ps)
    salida = {"subgrupos": sub.to_dict(orient="records"), "psi": ps.round(4).to_dict(), "nivel": ps.map(nivel).to_dict(),
              "limites": {"moderada": LIMITES[0], "fuerte": LIMITES[1]}, "periodos": PERIODOS}
    with open(os.path.join(RAIZ, "ventas", "resultados", "v5_gobernanza.json"), "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False, indent=1)
    print("\nGuardado: ventas/resultados/v5_gobernanza.json y figuras V5_01 y V5_02")


if __name__ == "__main__":
    main()
