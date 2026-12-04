"""Analisis de sesgos de los modelos (Hito 7.4, etica y gobernanza).

Aqui no hay personas: el "sesgo" que importa es que el modelo funcione peor en ciertos contextos
de operacion. Se comparan los modelos por subgrupos:

  - Tipo de dia: quincena (mas demanda, pagos de nomina) frente a dia normal.
  - Franja horaria: madrugada, manana, tarde y noche (segun la hora de inicio).
  - Tipo de falla: latencia, saturacion, errores y la falla no vista (lentitud_pasarela).

Las alertas se calculan sobre el dia completo (como en produccion) y despues cada falla y cada
falsa alarma se asigna al subgrupo en el que empezo. Asi las metricas son las mismas de
modelos/metricas.py, solo que repartidas.

Como en prueba hay pocos dias de quincena (5 de 21), la diferencia entre grupos se acompana de un
intervalo de confianza del 95 % por bootstrap de escenarios (2.000 repeticiones, semilla 42).

Uso (desde la raiz del proyecto):
    python -m modelos.sesgos
Salida: modelos/resultados/h7_sesgos.json y docs/evidencias/H7_05_sesgos_quincena.png
"""
import json
import os

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from modelos.metricas import SEGUIDAS_ANOMALIA, alerta_umbral_fijo, alertas

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORO = os.path.join(RAIZ, "datos", "lake", "oro")
ARTEFACTOS = os.path.join(RAIZ, "modelos", "artefactos")
VENTANA_PREVIA = 5
FRANJAS = [(0, 6, "madrugada (0-5 h)"), (6, 12, "manana (6-11 h)"), (12, 18, "tarde (12-17 h)"), (18, 24, "noche (18-23 h)")]
MODELOS = {  # nombre en el informe -> (artefacto, datos que usa)
    "Umbral fijo": (None, "modelado"),
    "XGBoost (hito 3, archivado)": ("modelo_xgboost", "modelado"),
    "Deteccion temporal (produccion)": ("modelo_deteccion_temporal", "modelado_temporal"),
    "Anticipacion (produccion)": ("modelo_anticipacion", "modelado_temporal"),
    "LOF (produccion)": ("modelo_lof", "modelado"),
}


def cargar(carpeta, conj):
    return pd.read_parquet(os.path.join(ORO, carpeta, f"{conj}.parquet")).sort_values(["id_simulacion", "minuto"]).reset_index(drop=True)


def franja(hora):
    for ini, fin, nombre in FRANJAS:
        if ini <= hora < fin:
            return nombre
    return None


def calcular_alerta(nombre, datos):
    art_nombre, carpeta = MODELOS[nombre]
    df = datos[carpeta]
    if art_nombre is None:
        return alerta_umbral_fijo(df)
    art = joblib.load(os.path.join(ARTEFACTOS, f"{art_nombre}.joblib"))
    X = df[art["variables"]]
    if art.get("escalado"):
        X = joblib.load(os.path.join(ARTEFACTOS, "escalador.joblib")).transform(X)
        return alertas(df, -art["modelo"].score_samples(X) >= art["umbral"], SEGUIDAS_ANOMALIA)
    return alertas(df, art["modelo"].predict_proba(X)[:, 1] >= art["umbral"])


def eventos(df, alerta):
    """Tabla de fallas (detectada, MTTD) y tabla de falsas alarmas, cada una con su contexto."""
    d = df[["id_simulacion", "minuto", "hora", "es_quincena", "tipo_falla", "incidente_actual", "incidente_5min", "id_falla"]].copy()
    d["alerta"] = np.asarray(alerta, dtype=bool)

    filas = []
    for (esc, idf), z in d[d["id_falla"] > 0].groupby(["id_simulacion", "id_falla"]):
        ini, fin = z["minuto"].min(), z["minuto"].max()
        w = d[(d["id_simulacion"] == esc) & d["minuto"].between(ini - VENTANA_PREVIA, fin) & d["alerta"]]
        primera = z.iloc[0]
        filas.append({"id_simulacion": esc, "es_quincena": int(primera["es_quincena"]), "franja": franja(primera["hora"]),
                      "tipo_falla": primera["tipo_falla"], "detectada": len(w) > 0,
                      "mttd": float(w["minuto"].min() - ini + 1) if len(w) else np.nan})
    fallas = pd.DataFrame(filas)

    inicio = d["alerta"] & ~d.groupby("id_simulacion")["alerta"].shift(1, fill_value=False)
    falsas = d[inicio & (d["incidente_actual"] == 0) & (d["incidente_5min"] == 0)].copy()
    falsas["franja"] = falsas["hora"].map(franja)
    return fallas, falsas


def resumir(fallas, falsas, minutos):
    """minutos: cuantos minutos de operacion tiene el subgrupo (para pasar a falsas alarmas por dia)."""
    return {"fallas": int(len(fallas)),
            "recall_incidentes": float(fallas["detectada"].mean()) if len(fallas) else np.nan,
            "mttd_min": float(fallas["mttd"].mean()) if fallas["detectada"].any() else np.nan,
            "falsas_alarmas": int(len(falsas)),
            "falsas_alarmas_dia": len(falsas) / (minutos / 1440) if minutos else np.nan}


def por_escenario(df, fallas, falsas):
    """Conteos por escenario, para el bootstrap."""
    e = df.groupby("id_simulacion").agg(es_quincena=("es_quincena", "first"), minutos=("minuto", "size"))
    e["fallas"] = fallas.groupby("id_simulacion").size()
    e["detectadas"] = fallas.groupby("id_simulacion")["detectada"].sum()
    e["falsas"] = falsas.groupby("id_simulacion").size()
    return e.fillna(0)


def bootstrap_diferencia(esc, rep=2000, semilla=42):
    """IC 95 % de (quincena - normal) en falsas alarmas/dia y en recall, remuestreando escenarios dentro de cada grupo."""
    rng = np.random.default_rng(semilla)
    q, n = esc[esc["es_quincena"] == 1], esc[esc["es_quincena"] == 0]

    def tasas(g):
        fa = g["falsas"].sum() / (g["minutos"].sum() / 1440)
        rc = g["detectadas"].sum() / g["fallas"].sum() if g["fallas"].sum() else np.nan
        return fa, rc

    difs = []
    for _ in range(rep):
        fq, rq = tasas(q.iloc[rng.integers(0, len(q), len(q))])
        fn, rn = tasas(n.iloc[rng.integers(0, len(n), len(n))])
        difs.append((fq - fn, rq - rn))
    difs = np.array(difs)
    ic = lambda x: [round(float(np.nanpercentile(x, 2.5)), 4), round(float(np.nanpercentile(x, 97.5)), 4)]
    return {"falsas_alarmas_dia": ic(difs[:, 0]), "recall_incidentes": ic(difs[:, 1])}


def _r(x):
    if isinstance(x, dict):
        return {k: _r(v) for k, v in x.items()}
    if isinstance(x, float):
        return None if x != x else round(x, 4)
    return x


def analizar(conj):
    datos = {c: cargar(c, conj) for c in ["modelado", "modelado_temporal"]}
    a, b = datos["modelado"], datos["modelado_temporal"]
    assert (a[["id_simulacion", "minuto"]].to_numpy() == b[["id_simulacion", "minuto"]].to_numpy()).all(), "las tablas no estan alineadas"
    df = a
    minutos_dia = df.groupby("es_quincena").size()
    minutos_franja = df["hora"].map(franja).value_counts()

    salida = {"escenarios": {"quincena": int(df[df["es_quincena"] == 1]["id_simulacion"].nunique()),
                             "normal": int(df[df["es_quincena"] == 0]["id_simulacion"].nunique())},
              "modelos": {}}
    for nombre in MODELOS:
        fallas, falsas = eventos(df, calcular_alerta(nombre, datos))
        r = {"total": resumir(fallas, falsas, len(df)), "tipo_dia": {}, "franja": {}, "tipo_falla": {}}
        for v, etiqueta in [(1, "quincena"), (0, "normal")]:
            r["tipo_dia"][etiqueta] = resumir(fallas[fallas["es_quincena"] == v], falsas[falsas["es_quincena"] == v], minutos_dia.get(v, 0))
        for _, _, fr in FRANJAS:
            r["franja"][fr] = resumir(fallas[fallas["franja"] == fr], falsas[falsas["franja"] == fr], minutos_franja.get(fr, 0))
        for t in sorted(fallas["tipo_falla"].unique()):
            f = fallas[fallas["tipo_falla"] == t]
            r["tipo_falla"][t] = {"fallas": int(len(f)), "recall_incidentes": float(f["detectada"].mean()),
                                  "mttd_min": float(f["mttd"].mean()) if f["detectada"].any() else np.nan}
        q, n = r["tipo_dia"]["quincena"], r["tipo_dia"]["normal"]
        r["brecha_quincena_menos_normal"] = {"falsas_alarmas_dia": q["falsas_alarmas_dia"] - n["falsas_alarmas_dia"],
                                             "recall_incidentes": q["recall_incidentes"] - n["recall_incidentes"],
                                             "mttd_min": q["mttd_min"] - n["mttd_min"]}
        if salida["escenarios"]["quincena"] >= 2 and salida["escenarios"]["normal"] >= 2:
            r["ic95_brecha"] = bootstrap_diferencia(por_escenario(df, fallas, falsas))
        salida["modelos"][nombre] = r
    return _r(salida)


def figura(res, ruta):
    p = res["prueba"]["modelos"]
    nombres = list(p)
    cortos = [n.replace(" (produccion)", "\n(produccion)").replace(" (hito 3, archivado)", "\n(archivado)") for n in nombres]
    x = np.arange(len(nombres))
    colores = {"quincena": "#c2410c", "normal": "#2563eb"}
    fig, ax = plt.subplots(1, 3, figsize=(16, 4.8))

    for k, (metrica, titulo) in enumerate([("falsas_alarmas_dia", "Falsas alarmas por dia"), ("recall_incidentes", "Fallas detectadas (recall)")]):
        for j, g in enumerate(["quincena", "normal"]):
            v = [p[n]["tipo_dia"][g][metrica] or 0 for n in nombres]
            barras = ax[k].bar(x + (j - 0.5) * 0.38, v, 0.38, label=g, color=colores[g])
            for b, val in zip(barras, v):
                ax[k].text(b.get_x() + b.get_width() / 2, b.get_height(), f"{val:.2f}" if metrica == "falsas_alarmas_dia" else f"{val:.0%}",
                           ha="center", va="bottom", fontsize=7.5)
        ax[k].set_xticks(x, cortos, fontsize=7.5)
        ax[k].set_title(f"{titulo}: quincena frente a dia normal (prueba)", fontsize=9.5)
        ax[k].legend(fontsize=8)
    ax[1].set_ylim(0, 1.12)

    fr = [f for _, _, f in FRANJAS]
    for n, estilo in zip(nombres, ["-o", "--s", "-^", "-d", ":v"]):
        ax[2].plot(range(len(fr)), [p[n]["franja"][f]["falsas_alarmas_dia"] for f in fr], estilo, label=n, markersize=5)
    ax[2].set_xticks(range(len(fr)), [f.split(" ")[0] for f in fr], fontsize=8)
    ax[2].set_title("Falsas alarmas por dia segun la franja horaria (prueba)", fontsize=9.5)
    ax[2].set_ylabel("falsas alarmas por dia equivalente", fontsize=8)
    ax[2].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(ruta, dpi=130, bbox_inches="tight")


def main():
    res = {"metodo": ("Alertas calculadas sobre el dia completo; cada falla y cada falsa alarma se asigna al subgrupo "
                      "donde empieza. Falsas alarmas por dia = falsas del subgrupo / (minutos del subgrupo / 1440). "
                      "IC 95 % de la brecha por bootstrap de escenarios (2000 repeticiones, semilla 42)."),
           "prueba": analizar("prueba"), "no_visto": analizar("no_visto")}

    for conj in ["prueba", "no_visto"]:
        print(f"\n=== {conj} ({res[conj]['escenarios']}) ===")
        filas = []
        for n, r in res[conj]["modelos"].items():
            q, m = r["tipo_dia"]["quincena"], r["tipo_dia"]["normal"]
            filas.append({"modelo": n, "FA/dia quinc": q["falsas_alarmas_dia"], "FA/dia normal": m["falsas_alarmas_dia"],
                          "recall quinc": q["recall_incidentes"], "recall normal": m["recall_incidentes"],
                          "MTTD quinc": q["mttd_min"], "MTTD normal": m["mttd_min"],
                          "IC95 brecha FA": r.get("ic95_brecha", {}).get("falsas_alarmas_dia")})
        print(pd.DataFrame(filas).set_index("modelo").to_string())
        print("\nRecall por tipo de falla:")
        print(pd.DataFrame({n: {t: v["recall_incidentes"] for t, v in r["tipo_falla"].items()} for n, r in res[conj]["modelos"].items()}).to_string())
        print("\nFalsas alarmas/dia por franja:")
        print(pd.DataFrame({n: {f: v["falsas_alarmas_dia"] for f, v in r["franja"].items()} for n, r in res[conj]["modelos"].items()}).round(2).to_string())

    ruta_fig = os.path.join(RAIZ, "docs", "evidencias", "H7_05_sesgos_quincena.png")
    figura(res, ruta_fig)
    with open(os.path.join(RAIZ, "modelos", "resultados", "h7_sesgos.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)
    print(f"\nGuardado: modelos/resultados/h7_sesgos.json y {ruta_fig}")


if __name__ == "__main__":
    main()
