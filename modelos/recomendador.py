"""Recomendador de acciones del runbook (Hito 6.3).

Dado un incidente nuevo (sus sintomas en los primeros minutos), busca los incidentes pasados
mas parecidos (vecinos mas cercanos) y recomienda la accion del runbook que se uso en ellos.
Combina cuatro fuentes que ya se construyeron en hitos anteriores:
  1. k vecinos mas cercanos sobre los sintomas (fuente principal)
  2. reglas de diagnostico de asociacion (h4_reglas.json)
  3. el grupo de k-means de incidentes (modelo_kmeans_incidentes.joblib)
  4. el clasificador de logs TF-IDF (modelo_logs_nlp.joblib), solo si hay texto de logs
Si el incidente esta muy lejos de todo lo conocido, recomienda escalar (runbook 'desconocido').
"""
import json
import os
import re
from collections import Counter

import numpy as np
import pandas as pd
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

from modelos.runbook import accion

METRICAS = ["latencia_p95", "tasa_error", "uso_conexiones_bd", "longitud_cola"]
VARIABLES = [f"{c}_{s}" for c in METRICAS for s in ("max", "media", "subida")]
TIPOS_CONOCIDOS = ["latencia", "errores", "saturacion"]
# Los logs pesan mas porque en el Hito 5 el texto identifico el tipo de falla con F1 = 1,0
PESOS = {"vecinos": 0.5, "reglas": 0.2, "kmeans": 0.2, "logs": 0.6}


# ----------------------------------------------------------------------------- sintomas
def transformar(df):
    """Log con signo en latencia y cola (tienen colas muy largas), igual que en el notebook 07."""
    X = df[VARIABLES].astype(float).copy()
    for c in [k for k in VARIABLES if k.startswith(("latencia_p95", "longitud_cola"))]:
        X[c] = np.sign(X[c]) * np.log1p(np.abs(X[c]))
    return X


def sintomas(tel_esc, inicio_min, fin_min=None, minutos=None):
    """Resume la telemetria de un incidente en las variables del recomendador.

    tel_esc: telemetria por minuto de UN escenario, con indice = minuto.
    minutos: cuantos minutos del incidente se han observado (None = todo el incidente).
    El periodo 'previo' son los 5 minutos antes del inicio, igual que en oro.incidentes.
    """
    ini = int(np.floor(inicio_min))
    fin = int(np.ceil(fin_min)) if fin_min is not None else ini + (minutos or 1)
    if minutos is not None:
        fin = min(fin, ini + minutos)
    durante = tel_esc.loc[ini:fin - 1]
    antes = tel_esc.loc[max(0, ini - 5):ini - 1]
    fila = {}
    for c in METRICAS:
        media = durante[c].mean()
        previo = antes[c].mean() if len(antes) else media
        fila[f"{c}_max"] = durante[c].max()
        fila[f"{c}_media"] = media
        fila[f"{c}_previo"] = previo
        fila[f"{c}_subida"] = media - previo
    return fila


def tabla_sintomas(telemetria, fallas, minutos=None):
    """Una fila de sintomas por falla. fallas necesita id_simulacion, id_falla, tipo, inicio_min, fin_min."""
    tg = {k: g.set_index("minuto").sort_index() for k, g in telemetria.groupby("id_simulacion", observed=True)}
    filas = []
    for _, f in fallas.iterrows():
        z = tg.get(f["id_simulacion"])
        if z is None:
            continue
        s = sintomas(z, f["inicio_min"], f["fin_min"], minutos)
        filas.append({"id_simulacion": f["id_simulacion"], "id_falla": int(f["id_falla"]), "tipo": f["tipo"], **s})
    return pd.DataFrame(filas).dropna(subset=VARIABLES).reset_index(drop=True)


# ----------------------------------------------------------------------------- reglas
def regla_diagnostico(s, limites):
    """Aplica las reglas de diagnostico de h4_reglas.json (conf. >= 0,875) a un incidente.

    Solo se usan las reglas de los tipos conocidos: la de 'lentitud_pasarela' se mino con todos
    los incidentes y usarla aqui seria hacer trampa con la falla no vista.
    """
    pool_p99 = limites["uso_conexiones_bd_p99_normal"]
    cola_alta = s["longitud_cola_max"] > max(limites["longitud_cola_p99_normal"], 0.5)
    if s["uso_conexiones_bd_max"] > 0.9:
        return "saturacion", "pool BD saturado (> 90 %) -> saturacion (conf. 1,00)"
    if s["latencia_p95_max"] <= 800 and s["uso_conexiones_bd_max"] <= pool_p99:
        return "errores", "latencia normal (<= 800 ms) y pool BD normal -> errores (conf. 1,00)"
    if cola_alta and s["tasa_error_max"] <= 0.02:
        return "latencia", "cola alta y error bajo (<= 2 %) -> latencia (conf. 0,875)"
    return None, "ninguna regla se cumple"


# ----------------------------------------------------------------------------- logs
def normalizar_log(linea):
    """Igual que en analisis/11_logs_nlp.ipynb: quita fecha, ids, bancos y numeros."""
    s = linea.split(" ", 1)[1].lower()
    s = re.sub(r"request_id=[0-9a-f]+", "request_id=<id>", s)
    s = re.sub(r"banco_\d", "<banco>", s)
    s = re.sub(r"\d+(\.\d+)?", "<num>", s)
    return s


# ----------------------------------------------------------------------------- recomendador
class Recomendador:
    def __init__(self, k=5, cuantil_novedad=0.99, kmeans=None, nlp=None, limites=None):
        self.k, self.cuantil_novedad = k, cuantil_novedad
        self.kmeans, self.nlp, self.limites = kmeans, nlp, limites

    def fit(self, base):
        """base: DataFrame con VARIABLES, 'tipo', 'id_simulacion' e 'id_falla' (incidentes pasados)."""
        self.base = base.reset_index(drop=True).copy()
        self.escalador = StandardScaler().fit(transformar(self.base))
        self.Xb = self.escalador.transform(transformar(self.base))
        self.nn = NearestNeighbors(n_neighbors=min(self.k + 1, len(self.base))).fit(self.Xb)
        d, _ = self.nn.kneighbors(self.Xb)
        self.umbral_novedad = float(np.quantile(d[:, 1], self.cuantil_novedad))  # sin contarse a si mismo
        return self

    # --- cada fuente por separado
    def _vecinos(self, x):
        d, i = self.nn.kneighbors(x, n_neighbors=self.k)
        d, i = d[0], i[0]
        w = 1.0 / (d + 1e-6)
        votos = Counter()
        for wi, ii in zip(w, i):
            votos[self.base.loc[ii, "tipo"]] += wi
        tot = sum(votos.values())
        proba = {t: v / tot for t, v in votos.items()}
        vec = [{"id_simulacion": self.base.loc[ii, "id_simulacion"], "id_falla": int(self.base.loc[ii, "id_falla"]),
                "tipo": self.base.loc[ii, "tipo"], "distancia": round(float(di), 3)} for di, ii in zip(d, i)]
        return proba, vec, float(d[0])

    def _kmeans(self, s):
        if self.kmeans is None:
            return None
        km = self.kmeans
        x = km["escalador"].transform(transformar(pd.DataFrame([s]))[km["variables"]])
        g = int(km["kmeans"].predict(x)[0])
        return g, km["nombres"][g]

    def _logs(self, lineas):
        """lineas: lista de lineas WARN/ERROR, o lista de listas (una por minuto).

        El clasificador del Hito 5 se entreno con un documento por minuto, asi que cada minuto
        se clasifica por separado y se promedian las probabilidades.
        """
        if self.nlp is None or not lineas:
            return None
        minutos = [lineas] if isinstance(lineas[0], str) else [l for l in lineas if l]
        if not minutos:
            return None
        textos = [" | ".join(normalizar_log(l) for l in ls) for ls in minutos]
        m = self.nlp["modelo"]
        p = m.predict_proba(self.nlp["tfidf"].transform(textos)).mean(axis=0)
        proba = dict(zip(m.classes_, p))
        proba.pop("ninguna", None)
        if not proba:
            return None
        t = max(proba, key=proba.get)
        return t, float(proba[t])

    # --- recomendacion combinada
    def recomendar(self, s, lineas_log=None):
        """s: dict con VARIABLES (ver sintomas()). lineas_log: lineas WARN/ERROR del periodo (opcional)."""
        x = self.escalador.transform(transformar(pd.DataFrame([s])))
        proba_v, vecinos, d1 = self._vecinos(x)
        fuentes = {"vecinos": max(proba_v, key=proba_v.get)}
        votos = Counter({t: PESOS["vecinos"] * p for t, p in proba_v.items()})

        explicacion = []
        if self.limites is not None:
            t_r, txt = regla_diagnostico(s, self.limites)
            explicacion.append(f"regla: {txt}")
            if t_r:
                votos[t_r] += PESOS["reglas"]; fuentes["reglas"] = t_r
        g = self._kmeans(s)
        if g:
            votos[g[1]] += PESOS["kmeans"]; fuentes["kmeans"] = g[1]
            explicacion.append(f"k-means: grupo {g[0]} ({g[1]})")
        lg = self._logs(lineas_log)
        if lg:
            votos[lg[0]] += PESOS["logs"] * lg[1]; fuentes["logs"] = lg[0]
            explicacion.append(f"logs: {lg[0]} (prob. {lg[1]:.2f})")

        tipo = max(votos, key=votos.get)
        confianza = votos[tipo] / sum(votos.values())
        lejos = d1 > self.umbral_novedad
        # Los vecinos solo pueden votar por tipos que estan en la base. Si los logs senalan con
        # seguridad un tipo que la base no tiene, eso tambien es senal de incidente nuevo.
        logs_fuera = bool(lg and lg[1] >= 0.8 and lg[0] not in set(self.base["tipo"]))
        novedad = lejos or logs_fuera
        if lejos:
            explicacion.insert(0, f"distancia al vecino mas cercano {d1:.2f} > umbral {self.umbral_novedad:.2f}: incidente nuevo")
        if logs_fuera:
            explicacion.insert(0, f"los logs indican '{lg[0]}', una causa que no esta en la base de incidentes")
        if novedad:
            # Los vecinos no sirven aqui; si los logs senalan una causa con mucha seguridad, se sugiere
            # ese runbook (para que el operador lo confirme). Si no, se escala.
            if lg and lg[1] >= 0.8:
                tipo_final = lg[0]
                explicacion.append("se sugiere el runbook que indican los logs: confirmar antes de ejecutar")
            else:
                tipo_final = "desconocido"
        else:
            tipo_final = tipo
        rb = accion(tipo_final)
        return {"tipo_probable": tipo, "tipo_recomendado": tipo_final, "confianza": round(float(confianza), 3),
                "novedad": bool(novedad), "distancia_vecino": round(d1, 3), "fuentes": fuentes,
                "accion": rb["accion"], "codigo_runbook": rb["codigo"], "responsable": rb["responsable"],
                "prioridad": rb["prioridad"], "vecinos": vecinos, "explicacion": explicacion}


def cargar_limites(raiz):
    with open(os.path.join(raiz, "modelos", "resultados", "h4_reglas.json"), encoding="utf-8") as fh:
        return json.load(fh)["limites"]
