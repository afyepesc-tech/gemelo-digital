"""Árbol de decisión para el pronóstico de la venta de la semana siguiente (paso V2b).

Es un modelo SUPERVISADO: aprende de la historia real de ventas (la respuesta conocida es la venta de cada
semana) con las mismas 20 variables del modelo XGBoost de V2 (rezagos, medias, calendario y tienda).

Dos árboles, para dos preguntas distintas:
  1. Árbol ajustado: ¿qué tan bien pronostica un solo árbol frente a XGBoost y las reglas ingenuas?
     Su profundidad se elige en cada corte con las 13 semanas anteriores (sin mirar la prueba).
  2. Árbol explicativo de profundidad 3: ¿qué reglas sencillas usa? Se puede leer como "si el promedio de
     las últimas 4 semanas es mayor que X y es la semana antes de Navidad, entonces...". También se mide su
     error, para saber cuánto cuesta que sea legible.

La validación es la misma de V2: 3 cortes de 13 semanas, pronóstico a una semana y WMAE con las semanas
festivas pesando 5. El "sistema combinado con árbol" usa, como en V2, la regla "igual que hace un año" en
temporada alta.

Uso (desde la raíz del proyecto):
    python -m ventas.arbol
Salida: ventas/resultados/v2b_arbol.json, modelos/artefactos/modelo_arbol_ventas.joblib, columna `arbol` en
oro/ventas_pronostico_validacion y figuras V2b_01 a V2b_03
"""
import json
import os
import time
from datetime import datetime

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeRegressor, plot_tree

from ventas import pronostico as P

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARTEFACTO = os.path.join(RAIZ, "modelos", "artefactos", "modelo_arbol_ventas.joblib")
RESULTADO = os.path.join(RAIZ, "ventas", "resultados", "v2b_arbol.json")
VALIDACION = os.path.join(RAIZ, "datos", "lake", "oro", "ventas_pronostico_validacion.parquet")
EV = os.path.join(RAIZ, "docs", "evidencias")
# En la primera corrida (4 a 15) siempre ganó 15 y el error seguía bajando: la rejilla se amplió
PROFUNDIDADES = [4, 6, 8, 10, 12, 15, 18, 22, 28]
HOJA_MINIMA = 50
SEMILLA = 42
NOMBRES = {
    "lag1": "venta de la semana pasada", "lag2": "venta de hace 2 semanas", "lag3": "venta de hace 3 semanas",
    "lag51": "venta de hace 51 semanas", "lag52": "venta de hace un año", "lag53": "venta de hace 53 semanas",
    "media4": "promedio de las últimas 4 semanas", "media13": "promedio de las últimas 13 semanas",
    "desv13": "variación de las últimas 13 semanas", "max13": "máximo de las últimas 13 semanas",
    "semana_anio": "semana del año", "mes": "mes", "festivo": "semana con festivo",
    "accion_gracias": "semana de Acción de Gracias", "dias_a_navidad": "días que faltan para Navidad",
    "semana_antes_navidad": "semana antes de Navidad", "tienda": "número de tienda", "dept": "número de departamento",
    "tipo_n": "tipo de tienda (A=0, B=1, C=2)", "tamano": "tamaño de la tienda (pies²)",
}


def _arbol(profundidad):
    return DecisionTreeRegressor(max_depth=profundidad, min_samples_leaf=HOJA_MINIMA, random_state=SEMILLA)


def _ajustar(tr, profundidad):
    x = tr[P.VARIABLES].astype(float).fillna(-1)       # el árbol de sklearn no acepta vacíos: -1 = "no hay dato"
    m = _arbol(profundidad)
    m.fit(x, tr["ventas"], sample_weight=np.where(tr["festivo"] == 1, P.PESO_FESTIVO, 1))
    return m


def _predecir(m, d):
    return m.predict(d[P.VARIABLES].astype(float).fillna(-1))


def elegir_profundidad(tr, informar=print):
    """Profundidad con menor WMAE en las últimas 13 semanas del entrenamiento (la prueba no se mira)."""
    fin = tr["fecha"].max()
    corte = fin - pd.Timedelta(weeks=13)
    a, b = tr[tr["fecha"] <= corte], tr[(tr["fecha"] > corte) & ~tr["relleno"]]
    errores = {p: P.wmae(b["ventas"], _predecir(_ajustar(a, p), b), b["festivo"]) for p in PROFUNDIDADES}
    mejor = min(errores, key=errores.get)
    informar("    profundidad -> WMAE interno: " + " · ".join(f"{p}: {e:,.0f}" for p, e in errores.items()) + f" -> {mejor}")
    return mejor, errores


def validar(d, informar=print):
    """Mismos cortes que V2. Devuelve (predicciones por fila de prueba, tabla de métricas)."""
    filas, preds = [], []
    for nombre, ini, fin in P.CORTES:
        ini, fin = pd.Timestamp(ini), pd.Timestamp(fin)
        t0 = time.perf_counter()
        tr = d[d["fecha"] < ini]
        te = d[(d["fecha"] >= ini) & (d["fecha"] <= fin)].copy()
        informar(f"  {nombre}")
        prof, internos = elegir_profundidad(tr, informar)
        m = _ajustar(tr, prof)
        te["arbol"] = _predecir(m, te)
        te["arbol_3"] = _predecir(_ajustar(tr, 3), te)
        for k, p in P.ingenuos(te).items():
            te[k] = p
        te["arbol_combinado"] = P.combinar(te, te["arbol"])
        te["corte"] = nombre
        preds.append(te[["tienda", "categoria", "fecha", "corte", "arbol", "arbol_3", "arbol_combinado"]])
        real = te[~te["relleno"]]
        fila = {"corte": nombre, "profundidad_elegida": int(prof), "hojas": int(m.get_n_leaves()),
                "wmae_interno": {str(k): round(v, 1) for k, v in internos.items()}}
        for col in ("arbol", "arbol_3", "arbol_combinado", "ingenuo", "estacional", "media4"):
            fila[f"wmae_{col}"] = P.wmae(real["ventas"], real[col], real["festivo"])
        fila["segundos"] = round(time.perf_counter() - t0, 1)
        filas.append(fila)
    return pd.concat(preds, ignore_index=True), pd.DataFrame(filas)


def reglas(m, nombres_variables):
    """Hojas del árbol como reglas en español: condiciones, venta pronosticada y parte de las filas."""
    t = m.tree_
    total = t.weighted_n_node_samples[0]
    out = []

    def recorrer(nodo, condiciones):
        if t.children_left[nodo] == -1:
            out.append({"condiciones": condiciones, "venta_pronosticada": float(t.value[nodo][0][0]),
                        "parte_de_las_filas": float(t.weighted_n_node_samples[nodo] / total)})
            return
        var = nombres_variables[t.feature[nodo]]
        umbral = float(t.threshold[nodo])
        recorrer(t.children_left[nodo], condiciones + [{"variable": var, "nombre": NOMBRES.get(var, var), "signo": "<=", "valor": umbral}])
        recorrer(t.children_right[nodo], condiciones + [{"variable": var, "nombre": NOMBRES.get(var, var), "signo": ">", "valor": umbral}])

    recorrer(0, [])
    return out


def texto_condicion(c):
    v = c["valor"]
    if c["variable"] in ("festivo", "accion_gracias", "semana_antes_navidad"):
        return f"{'no es' if c['signo'] == '<=' else 'es'} {c['nombre']}"
    if c["variable"] in ("lag1", "lag2", "lag3", "lag51", "lag52", "lag53", "media4", "media13", "desv13", "max13"):
        return f"{c['nombre']} {'≤' if c['signo'] == '<=' else '>'} US$ {v:,.0f}".replace(",", ".")
    return f"{c['nombre']} {'≤' if c['signo'] == '<=' else '>'} {v:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")


def figuras(tabla, explicativo, ajustado, v2):
    cortes = tabla["corte"].tolist()
    x = np.arange(len(cortes))
    series = [("mejor regla ingenua", [min(r["wmae_ingenuo"], r["wmae_estacional"], r["wmae_media4"]) for _, r in tabla.iterrows()], "#eb6834"),
              ("árbol de profundidad 3", tabla["wmae_arbol_3"], "#c9a227"),
              ("árbol ajustado", tabla["wmae_arbol"], "#7c3aed"),
              ("árbol + regla en temporada alta", tabla["wmae_arbol_combinado"], "#a78bfa"),
              ("XGBoost (V2)", [c["wmae_modelo"] for c in v2], "#2a78d6"),
              ("XGBoost + regla en temporada alta (en uso)", [c["wmae_combinado"] for c in v2], "#1baf7a")]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    w = 0.13
    for i, (nombre, vals, color) in enumerate(series):
        ax.bar(x + (i - 2.5) * w, vals, w, label=nombre, color=color)
    ax.set_xticks(x, cortes)
    ax.set_ylabel("WMAE (US$ por tienda, departamento y semana)")
    ax.set_title("Pronóstico de la semana siguiente: árbol de decisión frente a XGBoost y las reglas ingenuas (3 cortes)", fontsize=10)
    ax.legend(fontsize=8, ncol=3)
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V2b_01_arbol_frente_a_xgboost.png"), dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(15, 6.5))
    plot_tree(explicativo, feature_names=[NOMBRES.get(v, v) for v in P.VARIABLES], filled=True, rounded=True,
              impurity=False, proportion=True, precision=0, fontsize=8, ax=ax)
    ax.set_title("Árbol de decisión de profundidad 3 (venta de la semana siguiente, US$): reglas que se pueden leer", fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V2b_02_arbol_profundidad_3.png"), dpi=130)
    plt.close(fig)

    imp = pd.Series(ajustado.feature_importances_, [NOMBRES.get(v, v) for v in P.VARIABLES]).sort_values().tail(10)
    fig, ax = plt.subplots(figsize=(8, 4.4))
    ax.barh(imp.index, imp.values, color="#7c3aed")
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_title("Variables que más usa el árbol ajustado (importancia por reducción del error)", fontsize=10)
    fig.tight_layout()
    fig.savefig(os.path.join(EV, "V2b_03_importancia_arbol.png"), dpi=130)
    plt.close(fig)


def ejecutar(informar=print):
    t0 = time.perf_counter()
    v, ctx, ti = P.cargar()
    g = P.rejilla(v)
    d = P.variables(g, ctx, ti)
    informar(f"Rejilla: {len(g):,} filas · variables: {len(P.VARIABLES)}")
    preds, tabla = validar(d, informar)
    with open(os.path.join(RAIZ, "ventas", "resultados", "v2_pronostico.json"), encoding="utf-8") as fh:
        v2 = json.load(fh)["cortes"]

    # Modelos finales con toda la historia: la profundidad más elegida en los cortes, y el de profundidad 3
    prof = int(tabla["profundidad_elegida"].mode().max())
    ajustado, explicativo = _ajustar(d, prof), _ajustar(d, 3)
    rg = reglas(explicativo, P.VARIABLES)
    for r in rg:
        r["texto"] = " y ".join(texto_condicion(c) for c in r["condiciones"])
    joblib.dump({"modelo": ajustado, "arbol_explicativo": explicativo, "variables": P.VARIABLES, "profundidad": prof,
                 "hoja_minima": HOJA_MINIMA, "objetivo": "ventas de la semana siguiente (US$)",
                 "entrenado_hasta": str(d["fecha"].max().date()), "peso_festivo": P.PESO_FESTIVO,
                 "descripcion": "Árbol de decisión de regresión (supervisado) con las variables de V2; "
                                "se usa para comparar con XGBoost y para explicar con reglas (profundidad 3)"}, ARTEFACTO)

    # La columna `arbol` se agrega a la tabla de validación que lee el portal (mismas filas que V2)
    val = pd.read_parquet(VALIDACION).drop(columns=["arbol"], errors="ignore")
    val = val.merge(preds[["tienda", "categoria", "fecha", "corte", "arbol"]], on=["tienda", "categoria", "fecha", "corte"], how="left")
    val.to_parquet(VALIDACION, index=False)

    figuras(tabla, explicativo, ajustado, v2)
    cortes = []
    for (_, r), c in zip(tabla.iterrows(), v2):
        mejor = min(("ingenuo", "estacional", "media4"), key=lambda k: r[f"wmae_{k}"])
        cortes.append({"corte": r["corte"], "profundidad_elegida": int(r["profundidad_elegida"]), "hojas": int(r["hojas"]),
                       "wmae_modelo": round(float(r["wmae_arbol"]), 1), "wmae_arbol_3": round(float(r["wmae_arbol_3"]), 1),
                       "wmae_combinado": round(float(r["wmae_arbol_combinado"]), 1),
                       "wmae_xgboost": round(c["wmae_modelo"], 1), "wmae_xgboost_combinado": round(c["wmae_combinado"], 1),
                       "mejor_ingenuo": mejor, "wmae_mejor_ingenuo": round(float(r[f"wmae_{mejor}"]), 1),
                       "mejora_vs_mejor_ingenuo": round(1 - float(r["wmae_arbol_combinado"]) / float(r[f"wmae_{mejor}"]), 4),
                       "wmae_interno": r["wmae_interno"]})
    prom = lambda k: round(float(np.mean([c[k] for c in cortes])), 1)
    res = {
        "pregunta": "¿Un árbol de decisión (modelo supervisado) pronostica la venta de la semana siguiente tan bien como XGBoost?",
        "metrica": f"WMAE (festivos x{P.PESO_FESTIVO}) sobre las filas reales; mismos cortes y filas que V2",
        "variables": P.VARIABLES,
        "cortes": cortes,
        "promedio_cortes": {"arbol": prom("wmae_modelo"), "arbol_3": prom("wmae_arbol_3"), "arbol_combinado": prom("wmae_combinado"),
                            "xgboost": prom("wmae_xgboost"), "xgboost_combinado": prom("wmae_xgboost_combinado"),
                            "mejor_ingenuo": prom("wmae_mejor_ingenuo")},
        "mejora_promedio_vs_mejor_ingenuo": round(float(np.mean([c["mejora_vs_mejor_ingenuo"] for c in cortes])), 4),
        "modelo_final": {"profundidad": prof, "hojas": int(ajustado.get_n_leaves()), "entrenado_hasta": str(d["fecha"].max().date())},
        "importancia": {k: round(float(x), 4) for k, x in sorted(zip(P.VARIABLES, ajustado.feature_importances_), key=lambda z: -z[1])},
        "reglas_profundidad_3": rg,
        "generado": datetime.now().isoformat(timespec="seconds"), "duracion_s": round(time.perf_counter() - t0, 1),
    }
    # Para el registro de modelos (mismo formato que v2_pronostico)
    res["promedio_cortes_registro"] = {"arbol": res["promedio_cortes"]["arbol"], "arbol_combinado": res["promedio_cortes"]["arbol_combinado"]}
    with open(RESULTADO, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    informar(f"Guardado: {RESULTADO} y {ARTEFACTO} ({res['duracion_s']} s)")
    return res


if __name__ == "__main__":
    r = ejecutar()
    print(json.dumps(r["promedio_cortes"], ensure_ascii=False))
    for x in r["reglas_profundidad_3"]:
        print(f"  si {x['texto']} -> US$ {x['venta_pronosticada']:,.0f} ({x['parte_de_las_filas']:.1%} de las filas)")
