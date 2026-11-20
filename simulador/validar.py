"""Paso 2.4: valida y calibra el simulador antes de empezar la mineria de datos.

Lee la telemetria desde MongoDB (o desde datos/telemetria.csv si se usa --csv) y revisa:
  1. Que el trafico normal cumpla los SLOs (si no, el simulador estaria mal calibrado).
  2. Que la demanda tenga el patron esperado (hora del dia y quincena).
  3. Que cada tipo de falla deje una "firma" distinta en las variables.
  4. Un diagnostico rapido de la alerta por umbral fijo, para saber si hay espacio para mejorarla.

Uso (desde la raiz del proyecto):
    python -m simulador.validar
    python -m simulador.validar --csv
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

EVID = os.path.join("docs", "evidencias")
ORDEN = ["ninguna", "latencia", "errores", "saturacion", "lentitud_pasarela"]
COLORES = {"ninguna": "#a0aec0", "latencia": "#e53e3e", "errores": "#805ad5",
           "saturacion": "#dd6b20", "lentitud_pasarela": "#319795"}


def cargar(desde_csv):
    if desde_csv:
        return pd.read_csv(os.path.join("datos", "telemetria.csv")), pd.read_csv(os.path.join("datos", "fallas.csv"))
    from dotenv import load_dotenv
    from pymongo import MongoClient
    load_dotenv()
    db = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))[os.getenv("MONGO_DB", "gemelo_digital")]
    tel = pd.DataFrame(list(db.telemetry.find({}, {"_id": 0})))
    fal = pd.DataFrame(list(db.fallas.find({}, {"_id": 0})))
    return tel, fal


def alerta_umbral(t, p95=800, error=0.02, seguidas=2):
    """Regla de la linea base definida en la Fase 1."""
    t = t.sort_values(["id_simulacion", "minuto"]).copy()
    t["supera"] = (t["latencia_p95"] > p95) | (t["tasa_error"] > error)
    racha = t.groupby("id_simulacion")["supera"].transform(
        lambda s: s.astype(int).groupby((~s).cumsum()).cumsum())
    t["alerta_umbral"] = racha >= seguidas
    return t


def diagnostico_umbral(t, fal):
    t = alerta_umbral(t)
    dias = t.groupby("id_simulacion")["dia"].nunique().sum()
    inicio = t["alerta_umbral"] & ~t.groupby("id_simulacion")["alerta_umbral"].shift(1, fill_value=False)
    fa = t[inicio & (t["incidente_actual"] == 0)]
    filas = []
    for _, f in fal.iterrows():
        z = t[(t["id_simulacion"] == f["id_simulacion"]) & (t["minuto"] >= np.floor(f["inicio_min"]))
              & (t["minuto"] < f["fin_min"]) & t["alerta_umbral"]]
        filas.append({"tipo": f["tipo"], "severidad": f["severidad"], "detectada": len(z) > 0,
                      "minutos_hasta_alerta": (z["minuto"].min() + 1 - f["inicio_min"]) if len(z) else np.nan})
    det = pd.DataFrame(filas)
    por_tipo = det.groupby("tipo").agg(fallas=("detectada", "size"), recall=("detectada", "mean"),
                                       mttd_min=("minutos_hasta_alerta", "mean"))
    return {
        "falsas_alarmas_por_dia": len(fa) / dias,
        "falsas_alarmas_en_quincena_pct": 100 * fa["es_quincena"].mean() if len(fa) else 0.0,
        "recall": det["detectada"].mean(),
        "mttd_min": det["minutos_hasta_alerta"].mean(),
        "por_tipo": por_tipo,
        "no_detectadas": det[~det["detectada"]],
    }


def chequeos(t, fal):
    sin_inc = t[t["incidente_actual"] == 0]
    normal = t[t["grupo"] == "normal"]
    disp_normal = 1 - (normal["tasa_error"] * normal["solicitudes_por_min"]).sum() / normal["solicitudes_por_min"].sum()
    p95_ok = (sin_inc["latencia_p95"] <= 800).mean()
    dem = sin_inc.groupby("es_quincena")["solicitudes_por_min"].mean()
    factor_q = dem.get(1, np.nan) / dem.get(0, np.nan)
    pct_inc = t["incidente_actual"].mean()

    def ratio(tipo, col):
        return t.loc[t["tipo_falla"] == tipo, col].median() / sin_inc[col].median()

    filas = [
        ("Disponibilidad en escenarios sin fallas >= 99,5 %", f"{100 * disp_normal:.3f} %", disp_normal >= 0.995),
        ("Minutos sin incidente con p95 <= 800 ms >= 99 %", f"{100 * p95_ok:.2f} %", p95_ok >= 0.99),
        ("Demanda en quincena entre 1,5x y 2,1x", f"{factor_q:.2f}x", 1.5 <= factor_q <= 2.1),
        ("Minutos en incidente entre 2 % y 8 %", f"{100 * pct_inc:.2f} %", 0.02 <= pct_inc <= 0.08),
        ("Falla 'latencia' sube la latencia p95 (>2x)", f"{ratio('latencia', 'latencia_p95'):.1f}x",
         ratio("latencia", "latencia_p95") > 2),
        ("Falla 'errores' sube la tasa de error (>10x)",
         f"{t.loc[t['tipo_falla'] == 'errores', 'tasa_error'].median() * 100:.1f} % vs "
         f"{sin_inc['tasa_error'].median() * 100:.1f} %",
         t.loc[t["tipo_falla"] == "errores", "tasa_error"].median() > 10 * max(sin_inc["tasa_error"].median(), 0.001)),
        ("Falla 'saturacion' sube el uso del pool (>3x)", f"{ratio('saturacion', 'uso_conexiones_bd'):.1f}x",
         ratio("saturacion", "uso_conexiones_bd") > 3),
        ("Hay fallas de los 4 tipos", ", ".join(sorted(fal["tipo"].unique())), fal["tipo"].nunique() == 4),
    ]
    return pd.DataFrame(filas, columns=["chequeo", "valor", "ok"])


def graficos(t, diag):
    os.makedirs(EVID, exist_ok=True)
    sin_inc = t[t["incidente_actual"] == 0]

    # 1. Patron de demanda
    fig, ax = plt.subplots(figsize=(10, 4.5))
    perfil = sin_inc.groupby(["es_quincena", "hora"])["solicitudes_por_min"].mean().unstack(0)
    ax.plot(perfil.index, perfil[0], marker="o", color="#2b6cb0", label="Dia normal")
    ax.plot(perfil.index, perfil[1], marker="o", color="#d69e2e", label="Dia de quincena")
    ax.set_xlabel("Hora del dia"); ax.set_ylabel("Solicitudes por minuto (promedio)")
    ax.set_title("Patron de demanda simulado por hora (minutos sin incidente)")
    ax.set_xticks(range(24)); ax.grid(alpha=0.3); ax.legend()
    fig.tight_layout(); fig.savefig(os.path.join(EVID, "F2_04_patron_demanda.png"), dpi=120); plt.close(fig)

    # 2. Firma de cada tipo de falla
    vars_ = [("latencia_p95", "Latencia p95 (ms, escala log)", True), ("tasa_error", "Tasa de error", False),
             ("uso_conexiones_bd", "Uso del pool de BD", False), ("longitud_cola", "Cola de la API", False)]
    fig, ejes = plt.subplots(2, 2, figsize=(13, 8))
    for ax, (col, titulo, log) in zip(ejes.ravel(), vars_):
        datos = [t.loc[t["tipo_falla"] == k, col].dropna() for k in ORDEN]
        cajas = ax.boxplot(datos, patch_artist=True, showfliers=False)
        for caja, k in zip(cajas["boxes"], ORDEN):
            caja.set_facecolor(COLORES[k]); caja.set_alpha(0.7)
        ax.set_xticks(range(1, len(ORDEN) + 1), ["sin falla", "latencia", "errores", "saturacion", "lentitud\npasarela"], fontsize=9)
        ax.set_title(titulo, fontsize=10)
        if log:
            ax.set_yscale("log"); ax.axhline(800, color="red", ls="--", lw=0.8)
        if col == "tasa_error":
            ax.axhline(0.02, color="red", ls="--", lw=0.8)
    fig.suptitle("Firma de cada tipo de falla en las variables (minutos con incidente activo)")
    fig.tight_layout(); fig.savefig(os.path.join(EVID, "F2_05_firmas_fallas.png"), dpi=120); plt.close(fig)

    # 3. Diagnostico de la alerta por umbral fijo
    pt = diag["por_tipo"]
    fig, ejes = plt.subplots(1, 2, figsize=(12, 4.2))
    ejes[0].bar(pt.index, 100 * pt["recall"], color=[COLORES[k] for k in pt.index])
    ejes[0].set_ylim(0, 105); ejes[0].set_ylabel("% de fallas detectadas")
    ejes[0].set_title("Umbral fijo: fallas detectadas por tipo")
    ejes[0].tick_params(axis="x", labelsize=8)
    for i, v in enumerate(pt["recall"]):
        ejes[0].text(i, 100 * v + 2, f"{100 * v:.0f} %", ha="center", fontsize=9)
    fa_q = diag["falsas_alarmas_en_quincena_pct"]
    ejes[1].pie([100 - fa_q, fa_q], labels=["Dia normal", "Dia de quincena"], colors=["#90cdf4", "#f6e05e"],
                autopct="%1.0f %%", startangle=90)
    ejes[1].set_title(f"Falsas alarmas del umbral: {diag['falsas_alarmas_por_dia']:.2f} por dia")
    fig.tight_layout(); fig.savefig(os.path.join(EVID, "F2_06_diagnostico_umbral.png"), dpi=120); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", action="store_true", help="leer desde datos/*.csv en lugar de MongoDB")
    args = ap.parse_args()

    t, fal = cargar(args.csv)
    print(f"Datos cargados: {len(t):,} ventanas, {t['id_simulacion'].nunique()} escenarios, {len(fal)} fallas")

    ch = chequeos(t, fal)
    diag = diagnostico_umbral(t, fal)
    graficos(t, diag)

    print("=" * 78)
    print(" CHEQUEOS DE CALIBRACION")
    print("=" * 78)
    for _, r in ch.iterrows():
        print(f" [{'OK' if r['ok'] else 'REVISAR':^7}] {r['chequeo']:<52} {r['valor']}")
    print("-" * 78)
    print(" DIAGNOSTICO DE LA ALERTA POR UMBRAL FIJO (p95 > 800 ms o error > 2 %, 2 min seguidos)")
    print(f"   Recall: {100 * diag['recall']:.1f} %   MTTD: {diag['mttd_min']:.2f} min   "
          f"Falsas alarmas: {diag['falsas_alarmas_por_dia']:.2f} por dia "
          f"({diag['falsas_alarmas_en_quincena_pct']:.0f} % en quincena)")
    print(diag["por_tipo"].round(2).to_string())
    nd = diag["no_detectadas"]
    if len(nd):
        print(f"   Fallas que el umbral no detecta: {len(nd)} -> "
              + ", ".join(f"{k}: {v}" for k, v in nd.groupby(['tipo', 'severidad']).size().items()))
    print("-" * 78)
    print(" Graficos: docs/evidencias/F2_04_patron_demanda.png | F2_05_firmas_fallas.png | F2_06_diagnostico_umbral.png")
    print(f" Resultado: {int(ch['ok'].sum())} de {len(ch)} chequeos OK")


if __name__ == "__main__":
    main()
