"""Modulo Ventas, paso 2: pronostico de las ventas de la semana siguiente por tienda y departamento.

Pregunta: un modelo de mineria de datos pronostica la venta de la semana siguiente mejor que las reglas
ingenuas que usaria cualquier negocio ("igual que la semana pasada", "igual que hace un anio",
"promedio de las ultimas 4 semanas")? Es el mismo esquema del proyecto: umbral fijo frente a modelo.

Metrica: WMAE (error absoluto medio ponderado) de la competencia de Kaggle de este dataset. Las semanas
con festivo pesan 5 y las demas 1. Se mide sobre las filas reales (no sobre las semanas rellenadas).

Pasos:
  1. rejilla(): calendario semanal completo por serie (tienda x departamento). Una semana sin fila
     es una semana sin ventas: se rellena con 0 desde la primera venta de la serie. Asi los rezagos
     ("hace 52 semanas") caen en la semana correcta y no en la fila anterior.
  2. variables(): rezagos y medias moviles (solo con informacion conocida al cerrar la semana anterior),
     calendario de la semana a pronosticar (festivo, semanas antes de Navidad, Accion de Gracias) y
     datos de la tienda. El contexto (IPC, desempleo, combustible, temperatura) va aparte para medir
     si aporta.
  3. validar(): validacion por cortes en el tiempo (nunca se entrena con semanas futuras). Tres
     cortes de 13 semanas: fin de anio 2011 (Accion de Gracias y Navidad), inicio de 2012 (Super Bowl)
     y el final de los datos (Labor Day).
  4. Sistema combinado: en la validacion el modelo pierde en el fin de anio (solo habia visto una
     temporada navidena y sin el dato de hace 52 semanas). Por eso en la temporada alta (de unas 5
     semanas antes de Navidad a 2 semanas despues) se usa la regla "igual que hace un anio" y el resto
     del anio, el modelo.
  5. entrenar_final() y pronosticar_siguiente(): modelo con todas las semanas y pronostico de la
     semana que sigue a los datos (2 de noviembre de 2012).

Uso: python -m ventas.pronostico   (o el notebook analisis/14_ventas_pronostico.ipynb)
"""
import json
import os
import time
from datetime import datetime

import joblib
import numpy as np
import pandas as pd

LAGO = os.path.join("datos", "lake")
RESULTADOS = os.path.join("ventas", "resultados")
ARTEFACTO = os.path.join("modelos", "artefactos", "modelo_pronostico_ventas.joblib")
SEMILLA = 42
PESO_FESTIVO = 5
TEMPORADA_ALTA = (-14, 35)   # dias hasta Navidad: del ~20 de noviembre (Accion de Gracias) al ~8 de enero

CORTES = [  # (nombre, primera semana de prueba, ultima semana de prueba)
    ("Fin de año 2011", "2011-10-28", "2012-01-20"),
    ("Inicio de 2012", "2012-02-03", "2012-04-27"),
    ("Final de los datos", "2012-08-03", "2012-10-26"),
]
REZAGOS = ["lag1", "lag2", "lag3", "lag51", "lag52", "lag53", "media4", "media13", "desv13", "max13"]
CALENDARIO = ["semana_anio", "mes", "festivo", "accion_gracias", "dias_a_navidad", "semana_antes_navidad"]
TIENDA = ["tienda", "dept", "tipo_n", "tamano"]
CONTEXTO = ["temperatura_c", "combustible_usd_galon", "ipc", "desempleo_pct", "descuento_total"]
VARIABLES = REZAGOS + CALENDARIO + TIENDA
PARAMETROS = dict(n_estimators=600, learning_rate=0.05, max_depth=8, subsample=0.8, colsample_bytree=0.8,
                  min_child_weight=5, objective="reg:absoluteerror", random_state=SEMILLA, n_jobs=-1)


# ----------------------------------------------------------------------------- datos
def cargar():
    v = pd.read_parquet(os.path.join(LAGO, "plata", "ventas_semanal.parquet"))
    ctx = pd.read_parquet(os.path.join(LAGO, "plata", "ventas_contexto.parquet"))
    ti = pd.read_parquet(os.path.join(LAGO, "plata", "ventas_tiendas.parquet"))
    return v, ctx, ti


def rejilla(v, semanas=None):
    """Una fila por serie y semana, desde la primera venta de la serie hasta la ultima semana.
    `relleno` marca las semanas que no venian en el archivo (ventas = 0)."""
    semanas = pd.DatetimeIndex(sorted(v["fecha"].unique()) if semanas is None else semanas)
    inicio = v.groupby(["tienda", "categoria"])["fecha"].min().rename("inicio").reset_index()
    todo = inicio.merge(pd.DataFrame({"fecha": semanas}), how="cross")
    todo = todo[todo["fecha"] >= todo["inicio"]].drop(columns="inicio")
    g = todo.merge(v[["tienda", "categoria", "fecha", "ventas"]], on=["tienda", "categoria", "fecha"], how="left")
    g["relleno"] = g["ventas"].isna()
    g["ventas"] = g["ventas"].fillna(0.0)
    return g.sort_values(["tienda", "categoria", "fecha"]).reset_index(drop=True)


def variables(g, ctx, ti):
    """Agrega las variables. La rejilla debe estar completa y ordenada (una fila por semana)."""
    d = g.copy()
    s = d.groupby(["tienda", "categoria"], sort=False)["ventas"]
    for k in (1, 2, 3, 51, 52, 53):
        d[f"lag{k}"] = s.shift(k)
    previo = s.shift(1)
    gp = previo.groupby([d["tienda"], d["categoria"]], sort=False)
    d["media4"] = gp.transform(lambda x: x.rolling(4, min_periods=1).mean())
    d["media13"] = gp.transform(lambda x: x.rolling(13, min_periods=1).mean())
    d["desv13"] = gp.transform(lambda x: x.rolling(13, min_periods=2).std())
    d["max13"] = gp.transform(lambda x: x.rolling(13, min_periods=1).max())

    # Calendario de la semana a pronosticar (se conoce de antemano). La fecha es el viernes de la semana.
    d["semana_anio"] = d["fecha"].dt.isocalendar().week.astype(int)
    d["mes"] = d["fecha"].dt.month
    navidad = pd.to_datetime(d["fecha"].dt.year.astype(str) + "-12-25")
    d["dias_a_navidad"] = (navidad - d["fecha"]).dt.days
    # El dataset marca como festiva la semana DESPUES de Navidad; el pico real es la semana anterior
    d["semana_antes_navidad"] = d["dias_a_navidad"].between(0, 6).astype(int)

    cal = ctx[["tienda", "fecha", "festivo"] + [c for c in CONTEXTO if c in ctx]].copy()
    cal["descuento_total"] = ctx[[f"descuento_{i}" for i in range(1, 6)]].sum(axis=1, min_count=1)
    d = d.drop(columns=[c for c in ("festivo",) if c in d]).merge(cal, on=["tienda", "fecha"], how="left")
    d["festivo"] = d["festivo"].fillna(False).astype(int)
    d["accion_gracias"] = ((d["festivo"] == 1) & (d["mes"] == 11)).astype(int)

    d = d.merge(ti[["tienda", "tipo", "tamano"]], on="tienda", how="left")
    d["tipo_n"] = d["tipo"].map({"A": 0, "B": 1, "C": 2})
    d["dept"] = d["categoria"].str[-2:].astype(int)
    return d


# ----------------------------------------------------------------------------- metricas
def wmae(real, pred, festivo):
    w = np.where(np.asarray(festivo).astype(bool), PESO_FESTIVO, 1)
    return float(np.sum(w * np.abs(np.asarray(real) - np.asarray(pred))) / np.sum(w))


def en_temporada_alta(d):
    return d["dias_a_navidad"].between(*TEMPORADA_ALTA) | (d["dias_a_navidad"] >= 351)   # hasta el ~8 de enero


def combinar(d, pred_modelo):
    """Sistema combinado: regla estacional en temporada alta y el modelo el resto del anio."""
    return np.where(en_temporada_alta(d), ingenuos(d)["estacional"], pred_modelo)


def ingenuos(d):
    """Las reglas que usaria un negocio sin modelo. Si no hay dato de hace un anio, se usa la semana pasada."""
    base = d["lag1"].fillna(0.0)
    return {"ingenuo": base,
            "estacional": d["lag52"].fillna(base),
            "media4": d["media4"].fillna(base)}


def _modelo():
    import xgboost as xgb
    return xgb.XGBRegressor(**PARAMETROS)


def _entrenar(tr, cols):
    m = _modelo()
    m.fit(tr[cols].astype(float), tr["ventas"], sample_weight=np.where(tr["festivo"] == 1, PESO_FESTIVO, 1))
    return m


# ----------------------------------------------------------------------------- validacion
def holt_winters_total(d, inicio, fin):
    """Holt-Winters sobre el total de la cadena, re-estimado cada semana (pronostico a 1 semana).
    Necesita 2 anios completos (104 semanas) de historia: si no los hay, devuelve None."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    total = d.groupby("fecha")["ventas"].sum()
    semanas = total.loc[inicio:fin].index
    pred = {}
    for s in semanas:
        hist = total.loc[:s - pd.Timedelta(days=1)]
        if len(hist) < 104:
            return None
        ajuste = ExponentialSmoothing(hist.values, trend="add", seasonal="add", seasonal_periods=52).fit()
        pred[s] = float(ajuste.forecast(1)[0])
    return pd.Series(pred)


def validar(d, cortes=CORTES, con_contexto=True, holt_winters=True, informar=print):
    """Validacion por cortes en el tiempo. Devuelve (predicciones de prueba, tabla de metricas)."""
    filas, preds = [], []
    for nombre, ini, fin in cortes:
        ini, fin = pd.Timestamp(ini), pd.Timestamp(fin)
        tr = d[d["fecha"] < ini]
        te = d[(d["fecha"] >= ini) & (d["fecha"] <= fin)].copy()
        t0 = time.perf_counter()
        te["modelo"] = _entrenar(tr, VARIABLES).predict(te[VARIABLES].astype(float))
        if con_contexto:
            te["modelo_contexto"] = _entrenar(tr, VARIABLES + CONTEXTO).predict(te[VARIABLES + CONTEXTO].astype(float))
        for k, p in ingenuos(te).items():
            te[k] = p
        te["combinado"] = combinar(te, te["modelo"])
        te["temporada_alta"] = en_temporada_alta(te)
        te["corte"] = nombre
        preds.append(te)
        real = te[~te["relleno"]]
        metodos = ["ingenuo", "estacional", "media4", "modelo", "combinado"] + (["modelo_contexto"] if con_contexto else [])
        fila = {"corte": nombre, "desde": str(ini.date()), "hasta": str(fin.date()), "semanas": int(te["fecha"].nunique()),
                "semanas_festivas": int(te.loc[te["festivo"] == 1, "fecha"].nunique()), "filas": int(len(real)),
                "semanas_temporada_alta": int(te.loc[te["temporada_alta"], "fecha"].nunique()),
                "filas_entrenamiento": int(len(tr))}
        for mtd in metodos:
            fila[f"wmae_{mtd}"] = wmae(real["ventas"], real[mtd], real["festivo"])
        fest = real[real["festivo"] == 1]
        if len(fest):
            for mtd in ("ingenuo", "estacional", "modelo", "combinado"):
                fila[f"mae_festivo_{mtd}"] = float(np.mean(np.abs(fest["ventas"] - fest[mtd])))
        # Total de la cadena por semana: lo que veria la gerencia
        tot = te.groupby("fecha")[["ventas"] + metodos].sum()
        for mtd in metodos:
            fila[f"mape_total_{mtd}"] = float(np.mean(np.abs(tot[mtd] / tot["ventas"] - 1)))
        if holt_winters:
            hw = holt_winters_total(d, ini, fin)
            fila["mape_total_holt_winters"] = float(np.mean(np.abs(hw / tot["ventas"] - 1))) if hw is not None else None
        # En cuantas series el modelo le gana a la mejor regla ingenua de ese corte
        mejor = min(("ingenuo", "estacional", "media4"), key=lambda k: fila[f"wmae_{k}"])
        por_serie = real.groupby(["tienda", "categoria"]).apply(
            lambda z: wmae(z["ventas"], z["combinado"], z["festivo"]) < wmae(z["ventas"], z[mejor], z["festivo"]), include_groups=False)
        fila["mejor_ingenuo"] = mejor
        fila["series_donde_gana_combinado"] = float(por_serie.mean())
        fila["mejora_modelo_vs_mejor_ingenuo"] = 1 - fila["wmae_modelo"] / fila[f"wmae_{mejor}"]
        fila["mejora_vs_mejor_ingenuo"] = 1 - fila["wmae_combinado"] / fila[f"wmae_{mejor}"]
        fila["segundos"] = round(time.perf_counter() - t0, 1)
        filas.append(fila)
        informar(f"  {nombre:<20} WMAE combinado {fila['wmae_combinado']:>7,.0f} | modelo {fila['wmae_modelo']:>7,.0f} "
                 f"| {mejor} {fila[f'wmae_{mejor}']:>7,.0f} | mejora {fila['mejora_vs_mejor_ingenuo']:.1%} | {fila['segundos']} s")
    return pd.concat(preds, ignore_index=True), pd.DataFrame(filas)


# ----------------------------------------------------------------------------- modelo final
def entrenar_final(d):
    m = _entrenar(d, VARIABLES)
    return {"modelo": m, "variables": VARIABLES, "objetivo": "ventas de la semana siguiente (US$)",
            "entrenado_hasta": str(d["fecha"].max().date()), "parametros": PARAMETROS, "peso_festivo": PESO_FESTIVO,
            "temporada_alta_dias_a_navidad": TEMPORADA_ALTA,
            "descripcion": "Sistema combinado: XGBoost (error absoluto) para la venta de la semana siguiente por tienda "
                           "y departamento; en temporada alta, la venta de la misma semana del anio anterior"}


def pronosticar_siguiente(g, ctx, ti, art, semanas_activa=13):
    """Pronostico de la semana que sigue a los datos para las series con alguna venta en las ultimas
    `semanas_activa` semanas (las demas se consideran cerradas)."""
    ultima = g["fecha"].max()
    siguiente = ultima + pd.Timedelta(weeks=1)
    recientes = g[g["fecha"] > ultima - pd.Timedelta(weeks=semanas_activa)]
    activas = recientes.groupby(["tienda", "categoria"])["ventas"].apply(lambda x: (x != 0).any())
    activas = activas[activas].reset_index()[["tienda", "categoria"]]
    nueva = activas.assign(fecha=siguiente, ventas=np.nan, relleno=False)
    d = variables(pd.concat([g, nueva], ignore_index=True).sort_values(["tienda", "categoria", "fecha"]), ctx, ti)
    x = d[d["fecha"] == siguiente].copy()
    x["modelo"] = art["modelo"].predict(x[art["variables"]].astype(float))
    x["pronostico"] = combinar(x, x["modelo"])
    x["fuente"] = np.where(en_temporada_alta(x), "estacional (temporada alta)", "modelo")
    for k, p in ingenuos(x).items():
        x[k] = p
    return x[["tienda", "categoria", "fecha", "pronostico", "fuente", "modelo", "ingenuo", "estacional", "media4", "festivo"]].reset_index(drop=True)


def ejecutar(informar=print):
    t0 = time.perf_counter()
    v, ctx, ti = cargar()
    g = rejilla(v)
    d = variables(g, ctx, ti)
    informar(f"Rejilla: {len(g):,} filas ({int(g['relleno'].sum()):,} semanas rellenadas con 0)")
    preds, tabla = validar(d, informar=informar)
    art = entrenar_final(d)
    sig = pronosticar_siguiente(g, ctx, ti, art)
    os.makedirs(os.path.dirname(ARTEFACTO), exist_ok=True)
    joblib.dump(art, ARTEFACTO)
    guardar_resultados(g, preds, tabla, art, sig, time.perf_counter() - t0)
    return d, preds, tabla, art, sig


def guardar_resultados(g, preds, tabla, art, sig, segundos=None):
    cols = ["tienda", "categoria", "fecha", "corte", "relleno", "festivo", "temporada_alta", "ventas", "combinado", "modelo",
            "ingenuo", "estacional", "media4"]
    preds[cols].rename(columns={"ventas": "real"}).to_parquet(os.path.join(LAGO, "oro", "ventas_pronostico_validacion.parquet"), index=False)
    sig.to_parquet(os.path.join(LAGO, "oro", "ventas_pronostico_siguiente.parquet"), index=False)
    imp = pd.Series(art["modelo"].feature_importances_, art["variables"]).sort_values(ascending=False)
    tot = lambda c: float(tabla[c].mean())
    res = {
        "pregunta": "¿El modelo pronostica la venta de la semana siguiente mejor que las reglas ingenuas?",
        "sistema": "combinado: regla estacional en temporada alta (dias a Navidad entre "
                   f"{TEMPORADA_ALTA[0]} y {TEMPORADA_ALTA[1]}, y 1a semana de enero) y el modelo el resto del anio",
        "metrica": f"WMAE (festivos x{PESO_FESTIVO}) sobre las filas reales",
        "rejilla": {"filas": int(len(g)), "rellenadas": int(g["relleno"].sum()), "series": int(g.groupby(["tienda", "categoria"]).ngroups)},
        "cortes": json.loads(tabla.to_json(orient="records")),
        "promedio_cortes": {c.replace("wmae_", ""): round(tot(c), 1) for c in tabla.columns if c.startswith("wmae_")},
        "mejora_promedio_vs_mejor_ingenuo": round(tot("mejora_vs_mejor_ingenuo"), 4),
        "importancia": {k: round(float(x), 4) for k, x in imp.items()},
        "modelo_final": {"entrenado_hasta": art["entrenado_hasta"], "variables": art["variables"], "parametros": art["parametros"]},
        "siguiente_semana": {"fecha": str(sig["fecha"].iloc[0].date()), "series": int(len(sig)),
                             "total_pronostico": round(float(sig["pronostico"].sum()), 2),
                             "total_estacional": round(float(sig["estacional"].sum()), 2),
                             "total_ingenuo": round(float(sig["ingenuo"].sum()), 2)},
        "generado": datetime.now().isoformat(timespec="seconds"),
        "duracion_s": round(segundos, 1) if segundos else None,
    }
    os.makedirs(RESULTADOS, exist_ok=True)
    with open(os.path.join(RESULTADOS, "v2_pronostico.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)
    return res


if __name__ == "__main__":
    ejecutar()
