"""Modulo Ventas, paso 3a: semanas anormales por tienda.

Pregunta: un detector de mineria de datos encuentra las semanas anormales de una tienda (una caida, un
pico o un departamento que deja de vender) mejor que la regla que usaria un negocio, "alertar si la
venta se aleja mas de 20 % de la misma semana del anio pasado"? Es la hipotesis H2 del proyecto llevada
a las ventas: el detector aprende solo con semanas normales.

Como no hay etiquetas de semanas anormales, la evaluacion se hace como en el gemelo digital: se inyectan
anomalias conocidas en 2012 (caidas, picos y el quiebre del departamento que mas vende) y se mide cuantas
encuentra cada metodo y cuantas falsas alarmas da en las semanas sin inyectar. Se repite con 5 semillas.

Variables de cada tienda y semana (solo con informacion conocida hasta esa semana):
  r_estacional: log(venta / esperado por hace un anio), con el anio pasado ajustado al nivel actual.
  r_reciente:   log(venta / mediana de las ultimas 5 semanas).
  r_doble:      la desviacion que se repite frente a las dos referencias (si una dice que sube y la
                otra que baja, es 0). Asi Accion de Gracias no es anormal (sube frente a las semanas
                recientes, pero no frente al anio pasado) y una semana rara del anio pasado no deja
                "eco" un anio despues.
  mezcla:       cuanto cambio el reparto de la venta entre departamentos (mitad de la distancia L1),
                frente a las ultimas 4 semanas y frente a hace un anio; se toma la menor.

Metodos: regla del 20 % (la del negocio), regla doble con escala robusta por tienda (MAD), Isolation
Forest, LOF (novelty, entrenado con el periodo de referencia de 2011) y la union de regla doble y LOF.
Queda en produccion la regla doble: LOF e Isolation Forest encuentran un poco mas, pero con 2 a 5
veces mas falsas alarmas en 2012 (el nivel de las tiendas se movio frente a 2011).

Uso: python -m ventas.anomalias   (o el notebook analisis/15_ventas_anomalias_segmentacion.ipynb)
"""
import json
import os
from datetime import datetime

import joblib
import numpy as np
import pandas as pd

from ventas.calendario import evento_cercano

LAGO = os.path.join("datos", "lake")
RESULTADOS = os.path.join("ventas", "resultados")
ARTEFACTO = os.path.join("modelos", "artefactos", "modelo_anomalias_ventas.joblib")
SEMILLA = 42
SEMILLAS = (42, 43, 44, 45, 46)
PRIMERA = 65                      # primera semana con hace un anio y 13 semanas antes (2011-05-06)
FIN_REFERENCIA = "2011-12-30"     # se aprende con 2011; se evalua en 2012
CUANTIL = 0.98                    # el umbral deja pasar como alerta el 2 % de las semanas de referencia
UMBRAL_REGLA = 0.20               # regla del negocio: +-20 % frente a la misma semana del anio pasado
FRACCION = 0.03                   # semanas de 2012 con anomalia inyectada
ECO = 4                           # semanas despues de una inyeccion que no cuentan como falsa alarma
PRODUCCION = "regla_doble"      # el que mejor equilibra deteccion y falsas alarmas en la evaluacion
VARIABLES = ["z_estacional", "z_reciente", "z_doble", "z_mezcla"]
TIPOS = {"caida": "Caída de 20 % a 40 %", "pico": "Pico de 25 % a 50 %",
         "quiebre": "Quiebre del departamento que más vende"}


# ----------------------------------------------------------------------------- datos
def cubo(v):
    """Ventas en un arreglo tienda x semana x departamento (0 si no hubo fila)."""
    p = v.pivot_table(index=["tienda", "fecha"], columns="categoria", values="ventas", aggfunc="sum", fill_value=0.0)
    tiendas = np.array(sorted(v["tienda"].unique()))
    semanas = pd.DatetimeIndex(sorted(v["fecha"].unique()))
    idx = pd.MultiIndex.from_product([tiendas, semanas], names=["tienda", "fecha"])
    p = p.reindex(idx, fill_value=0.0)
    return p.to_numpy().reshape(len(tiendas), len(semanas), p.shape[1]), tiendas, semanas, list(p.columns)


def caracteristicas(X, tiendas, semanas, desde=PRIMERA):
    """Una fila por tienda y semana desde `desde`."""
    T = X.sum(axis=2)
    S = X / np.where(T[..., None] == 0, 1, T[..., None])          # reparto entre departamentos
    filas = []
    for w in range(desde, len(semanas)):
        med13 = np.median(T[:, w - 13:w], axis=1)
        med13_pasado = np.median(T[:, w - 65:w - 52], axis=1)
        esp_e = T[:, w - 52] * med13 / med13_pasado
        esp_m = np.median(T[:, w - 5:w], axis=1)
        r_e = np.log(np.maximum(T[:, w], 1) / np.maximum(esp_e, 1))
        r_m = np.log(np.maximum(T[:, w], 1) / np.maximum(esp_m, 1))
        doble = np.where(np.sign(r_e) == np.sign(r_m), np.sign(r_e) * np.minimum(np.abs(r_e), np.abs(r_m)), 0.0)
        mez = np.minimum(0.5 * np.abs(S[:, w] - S[:, w - 4:w].mean(axis=1)).sum(axis=1),
                         0.5 * np.abs(S[:, w] - S[:, w - 52]).sum(axis=1))
        regla = T[:, w] / np.maximum(T[:, w - 52], 1) - 1
        filas.append(pd.DataFrame({"tienda": tiendas, "fecha": semanas[w], "w": w, "ventas": T[:, w],
                                   "esperado": esp_e, "r_estacional": r_e, "r_reciente": r_m, "r_doble": doble,
                                   "mezcla": mez, "regla_20": regla}))
    return pd.concat(filas, ignore_index=True)


# ----------------------------------------------------------------------------- detector
def ajustar(f, fin_referencia=FIN_REFERENCIA):
    """Escala robusta por tienda (mediana y MAD de la referencia), Isolation Forest, LOF y umbrales."""
    from sklearn.ensemble import IsolationForest
    from sklearn.neighbors import LocalOutlierFactor

    ref = f[f["fecha"] <= pd.Timestamp(fin_referencia)]
    escala = {}
    for c in ("r_estacional", "r_reciente", "r_doble", "mezcla"):
        g = ref.groupby("tienda")[c]
        med = g.median()
        mad = (ref[c] - ref["tienda"].map(med)).abs().groupby(ref["tienda"]).median() * 1.4826
        escala[c] = (med, mad.clip(lower=1e-3))
    det = {"escala": escala, "fin_referencia": fin_referencia, "cuantil": CUANTIL}
    z = estandarizar(f, det)
    zr = z[f["fecha"] <= pd.Timestamp(fin_referencia)]
    det["iforest"] = IsolationForest(n_estimators=300, random_state=SEMILLA, n_jobs=-1).fit(zr[VARIABLES])
    det["lof"] = LocalOutlierFactor(n_neighbors=35, novelty=True).fit(zr[VARIABLES])
    en_ref = f["fecha"] <= pd.Timestamp(fin_referencia)
    p = puntajes(z, det, f)
    det["normas"] = {m: float(np.quantile(p.loc[en_ref, m], 0.99)) for m in ("regla_doble", "lof")}
    p = puntajes(z, det, f)
    pr = p[en_ref]
    det["umbrales"] = {m: float(np.quantile(pr[m], CUANTIL)) for m in ("regla_doble", "iforest", "lof", "combinado")}
    det["umbrales"]["regla_20"] = UMBRAL_REGLA
    return det


def estandarizar(f, det):
    z = pd.DataFrame(index=f.index)
    for c, nombre in (("r_estacional", "z_estacional"), ("r_reciente", "z_reciente"), ("r_doble", "z_doble"), ("mezcla", "z_mezcla")):
        med, mad = det["escala"][c]
        if c == "r_doble":   # vale 0 en casi la mitad de las semanas: se mide en la escala de r_estacional
            mad = det["escala"]["r_estacional"][1]
            z[nombre] = f[c] / f["tienda"].map(mad)
        else:
            z[nombre] = (f[c] - f["tienda"].map(med)) / f["tienda"].map(mad)
    return z.fillna(0.0)


def puntajes(z, det, f):
    """Mayor = mas anormal."""
    p = pd.DataFrame(index=z.index)
    p["regla_20"] = f["regla_20"].abs()
    p["regla_doble"] = np.maximum(z["z_doble"].abs(), z["z_mezcla"])
    p["iforest"] = -det["iforest"].score_samples(z[VARIABLES])
    p["lof"] = -det["lof"].score_samples(z[VARIABLES])
    # Combinado: la regla doble (interpretable) o LOF, cada uno dividido por su cuantil 0,99 de la referencia
    if "normas" in det:
        p["combinado"] = np.maximum(p["regla_doble"] / det["normas"]["regla_doble"], p["lof"] / det["normas"]["lof"])
    return p


def alertas(f, det):
    z = estandarizar(f, det)
    p = puntajes(z, det, f)
    return p, pd.DataFrame({m: p[m] > u for m, u in det["umbrales"].items()})


# ----------------------------------------------------------------------------- evaluacion
def inyectar(X, semanas, semilla, desde="2012-01-06", fraccion=FRACCION):
    """Copia de X con anomalias en una fraccion de las tiendas-semana de 2012. Devuelve (X', etiquetas)."""
    rng = np.random.default_rng(semilla)
    X2 = X.copy()
    ws = np.where(semanas >= pd.Timestamp(desde))[0]
    pares = [(s, w) for s in range(X.shape[0]) for w in ws]
    n = int(round(len(pares) * fraccion))
    elegidos = [pares[i] for i in rng.choice(len(pares), n, replace=False)]
    filas = []
    for i, (s, w) in enumerate(elegidos):
        tipo = ("caida", "pico", "quiebre")[i % 3]
        if tipo == "caida":
            X2[s, w] *= rng.uniform(0.6, 0.8)
        elif tipo == "pico":
            X2[s, w] *= rng.uniform(1.25, 1.5)
        else:   # el departamento que mas vendio en las 13 semanas anteriores no vende esa semana
            d = int(np.argmax(X[s, w - 13:w].sum(axis=0)))
            X2[s, w, d] = 0.0
        filas.append({"s": s, "w": w, "tipo": tipo, "efecto_total": float(X2[s, w].sum() / X[s, w].sum() - 1)})
    return X2, pd.DataFrame(filas)


def evaluar(X, tiendas, semanas, det, semillas=SEMILLAS):
    """Recall por tipo, falsas alarmas por tienda y anio y precision de cada metodo en 2012."""
    filas, ejemplo = [], None
    for sem in semillas:
        X2, et = inyectar(X, semanas, sem)
        f = caracteristicas(X2, tiendas, semanas)
        _, al = alertas(f, det)
        prueba = f["fecha"] >= pd.Timestamp("2012-01-06")
        clave = list(zip(f["tienda"].map({t: i for i, t in enumerate(tiendas)}), f["w"]))
        tipo = pd.Series([None] * len(f), index=f.index, dtype=object)
        eco = pd.Series(False, index=f.index)
        mapa = {(r.s, r.w): r.tipo for r in et.itertuples()}
        ecos = {(r.s, r.w + k) for r in et.itertuples() for k in range(1, ECO + 1)}
        for i, c in enumerate(clave):
            if c in mapa:
                tipo.iloc[i] = mapa[c]
            elif c in ecos:
                eco.iloc[i] = True
        n_sem = int(prueba.sum() / len(tiendas))
        for m in al.columns:
            a = al[m] & prueba
            limpio = prueba & tipo.isna() & ~eco
            fa = int((a & limpio).sum())
            r = {"semilla": sem, "metodo": m, "inyectadas": int(tipo.notna().sum()),
                 "detectadas": int((a & tipo.notna()).sum()),
                 "falsas_alarmas": fa, "alertas_eco": int((a & eco).sum()),
                 "falsas_por_tienda_anio": fa / len(tiendas) * 52 / n_sem}
            for t in TIPOS:
                r[f"recall_{t}"] = float((a & (tipo == t)).sum() / max((tipo == t).sum(), 1))
            r["recall"] = r["detectadas"] / r["inyectadas"]
            r["precision"] = r["detectadas"] / max(r["detectadas"] + fa, 1)
            filas.append(r)
        if ejemplo is None:
            ejemplo = (f.assign(inyectada=tipo.values), al)
    res = pd.DataFrame(filas)
    tabla = res.drop(columns="semilla").groupby("metodo").mean().reindex(["regla_20", "regla_doble", "iforest", "lof", "combinado"])
    return tabla, res, ejemplo


# ----------------------------------------------------------------------------- semanas reales
def explicar(X, tiendas, semanas, deptos, f, p, al, det, metodo=PRODUCCION):
    """Tabla de las semanas reales con alerta: el motivo (la venta total o la mezcla de departamentos),
    el departamento que mas cambio y si cae cerca de una fecha especial (posible causa de calendario)."""
    a = f[al[metodo]].copy()
    z = estandarizar(f, det).loc[a.index]
    a["puntaje"] = p.loc[a.index, metodo] / det["umbrales"][metodo]
    a["motivo"] = np.where(z["z_doble"].abs() >= z["z_mezcla"], "venta", "mezcla")
    a["direccion"] = np.where(a["motivo"] == "mezcla", "cambia la mezcla", np.where(a["r_doble"] >= 0, "sube", "baja"))
    pos = {t: i for i, t in enumerate(tiendas)}
    deps, cambios = [], []
    for r in a.itertuples():
        s, w = pos[r.tienda], r.w
        if r.motivo == "venta":       # el departamento que mas aporta a la subida o a la caida
            dif = X[s, w] - np.median(X[s, w - 5:w], axis=0)
            d = int(np.argmax(dif * (1.0 if r.r_doble >= 0 else -1.0)))
            cambios.append(float(dif[d]))
        else:                         # el departamento cuyo peso en la venta cambio mas (puntos porcentuales)
            peso = X[s, w] / X[s, w].sum()
            antes = (X[s, w - 4:w] / X[s, w - 4:w].sum(axis=1, keepdims=True)).mean(axis=0)
            d = int(np.argmax(np.abs(peso - antes)))
            cambios.append(float(peso[d] - antes[d]))
        deps.append(deptos[d])
    a["departamento"] = deps
    a["cambio_departamento"] = cambios      # US$ si el motivo es la venta; puntos de participacion si es la mezcla
    a["cambio_vs_esperado"] = np.exp(a["r_estacional"]) - 1
    a["evento"] = [evento_cercano(x) for x in a["fecha"]]
    return a.sort_values("puntaje", ascending=False)


def ejecutar(informar=print):
    v = pd.read_parquet(os.path.join(LAGO, "plata", "ventas_semanal.parquet"))
    X, tiendas, semanas, deptos = cubo(v)
    f = caracteristicas(X, tiendas, semanas)
    det = ajustar(f)
    tabla, por_semilla, ejemplo = evaluar(X, tiendas, semanas, det)
    informar(tabla.round(3).to_string())
    p, al = alertas(f, det)
    reales = explicar(X, tiendas, semanas, deptos, f, p, al, det)
    guardar(det, f, p, al, reales, tabla, por_semilla)
    return X, tiendas, semanas, deptos, f, det, tabla, por_semilla, ejemplo, p, al, reales


def guardar(det, f, p, al, reales, tabla, por_semilla):
    art = {"modelo": det, "variables": VARIABLES, "metodo_produccion": PRODUCCION,
           "umbral": det["umbrales"][PRODUCCION], "entrenado_hasta": det["fin_referencia"],
           "descripcion": "Semanas anormales por tienda: regla doble (desviacion frente a hace un anio Y frente a "
                          "las ultimas 5 semanas) o cambio en la mezcla de departamentos, con escala robusta por "
                          "tienda; umbral = cuantil 0,98 de la referencia 2011. Isolation Forest y LOF se guardan "
                          "para comparar (dieron mas falsas alarmas)."}
    joblib.dump(art, ARTEFACTO)
    out = f[["tienda", "fecha", "ventas", "esperado", "r_estacional", "r_reciente", "mezcla"]].copy()
    out["puntaje"] = p[PRODUCCION] / det["umbrales"][PRODUCCION]
    out["alerta"] = al[PRODUCCION]
    out["alerta_regla_20"] = al["regla_20"]
    cols = ["motivo", "direccion", "departamento", "cambio_departamento", "evento"]
    out = out.join(reales[cols])
    out.to_parquet(os.path.join(LAGO, "oro", "ventas_anomalias.parquet"), index=False)

    con_evento = reales["evento"].notna()
    res = {
        "pregunta": "¿Un detector encuentra las semanas anormales de una tienda mejor que la regla del 20 % frente al año pasado?",
        "evaluacion": f"anomalias inyectadas en {FRACCION:.0%} de las tiendas-semana de 2012, {len(SEMILLAS)} semillas; "
                      f"umbral = cuantil {CUANTIL} de la referencia ({FIN_REFERENCIA}); las {ECO} semanas despues de "
                      "una inyeccion no cuentan como falsa alarma",
        "metodo_produccion": PRODUCCION,
        "metodos": json.loads(tabla.reset_index().to_json(orient="records")),
        "umbrales": det["umbrales"],
        "semanas_reales": {
            "evaluadas": int(len(f)), "desde": str(f["fecha"].min().date()),
            "alertas": int(al[PRODUCCION].sum()), "alertas_regla_20": int(al["regla_20"].sum()),
            "con_fecha_especial": int(con_evento.sum()),
            "por_evento": reales["evento"].value_counts().to_dict(),
            "por_direccion": reales["direccion"].value_counts().to_dict(),
            "por_motivo": reales["motivo"].value_counts().to_dict(),
            "top": json.loads(reales.head(15)[["tienda", "fecha", "ventas", "cambio_vs_esperado", "puntaje", "motivo",
                                                "direccion", "departamento", "cambio_departamento", "evento"]].to_json(orient="records", date_format="iso")),
        },
        "generado": datetime.now().isoformat(timespec="seconds"),
    }
    os.makedirs(RESULTADOS, exist_ok=True)
    with open(os.path.join(RESULTADOS, "v3_anomalias.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2, default=str)
    return res


if __name__ == "__main__":
    ejecutar()
