"""Carga los modelos entrenados y los aplica a la telemetria que llega por la API.

Modelos que se sirven (todos de modelos/artefactos/):
  - modelo_deteccion_temporal  XGBoost con 47 variables temporales: hay incidente ahora?
  - modelo_anticipacion        XGBoost con 47 variables temporales: empieza uno en 5 min?
  - modelo_lof                 LOF entrenado solo con trafico normal: red de seguridad (fallas nuevas)
  - modelo_recomendador        k vecinos + reglas + k-means + logs -> accion del runbook
Ademas se calcula la alerta de umbral fijo (la linea base del proyecto) para comparar.
"""
import os

import joblib
import numpy as np
import pandas as pd

from api.config import RAIZ
from modelos.metricas import SEGUIDAS_ANOMALIA, alerta_umbral_fijo
from modelos.recomendador import sintomas
from modelos.registro import leer as leer_registro, sha256
from modelos.runbook import accion
from modelos.variables_temporales import construir

ARTEFACTOS = os.path.join(RAIZ, "modelos", "artefactos")
NOMBRES = ["modelo_deteccion_temporal", "modelo_anticipacion", "modelo_lof", "modelo_recomendador"]


class ModeloNoConfiable(RuntimeError):
    """El artefacto no coincide con la version en produccion del registro: no se carga."""


class ServicioModelos:
    def __init__(self, carpeta=ARTEFACTOS, registro=None):
        """Verifica la huella de cada artefacto contra el registro ANTES de cargarlo.

        Un .joblib es un pickle: cargarlo ejecuta codigo. Por eso solo se cargan archivos cuyo
        SHA-256 coincide con la version en produccion de modelos/registro/registro_modelos.json.
        """
        reg = registro or leer_registro()
        self.m, self.version, self.registro = {}, {}, {}
        for n in NOMBRES + ["escalador"]:
            r = os.path.join(carpeta, f"{n}.joblib")
            if not os.path.exists(r):
                raise RuntimeError(f"Falta {r}. Ejecute los notebooks que lo generan (ver INSTALACION.md).")
            ent = reg.get("modelos", {}).get(n)
            if not ent or not ent.get("produccion"):
                raise ModeloNoConfiable(f"{n} no esta registrado en produccion. Ejecute: python -m modelos.registro registrar")
            v = next(x for x in ent["versiones"] if x["version"] == ent["produccion"])
            if sha256(r) != v["sha256"]:
                raise ModeloNoConfiable(f"{n}: el archivo no coincide con la version {v['version']} del registro "
                                        "(fue modificado o reentrenado sin registrar). No se carga.")
            obj = joblib.load(r)
            if n == "escalador":
                self.escalador = obj
            else:
                self.m[n] = obj
            self.version[n] = f"{v['version']}+{v['sha256'][:8]}"
            self.registro[n] = {"version": v["version"], "sha256": v["sha256"], "estado": ent.get("estado"),
                                "registrado": v["registrado"], "huella_datos": v["huella_datos"]["combinado"],
                                "git_commit": v["entorno"].get("git_commit"), "metricas": v.get("metricas", {})}

    # ------------------------------------------------------------------ prediccion por minuto
    def predecir(self, servicio, minutos):
        df = pd.DataFrame([m.model_dump() for m in minutos])
        df["id_simulacion"] = servicio
        df["hora"] = (df["minuto"] // 60) % 24
        advertencias = []
        if len(df) < 60:
            advertencias.append(f"se enviaron {len(df)} minutos; con menos de 60 la variable demanda_vs_hora es menos precisa")

        t = construir(df)
        ultimo = t.iloc[[-1]]
        res = {}
        for clave, n in [("deteccion", "modelo_deteccion_temporal"), ("anticipacion", "modelo_anticipacion")]:
            a = self.m[n]
            p = float(a["modelo"].predict_proba(ultimo[a["variables"]])[0, 1])
            res[clave] = {"probabilidad": round(p, 4), "umbral": round(float(a["umbral"]), 4), "alerta": p >= a["umbral"]}

        # LOF se valido exigiendo SEGUIDAS_ANOMALIA minutos seguidos sobre el umbral (notebook 06).
        # Con un solo minuto da ~9 falsas alarmas por dia; con 2, 0,29.
        lof = self.m["modelo_lof"]
        recientes = t.iloc[-SEGUIDAS_ANOMALIA:]
        puntajes = -lof["modelo"].score_samples(self.escalador.transform(recientes[lof["variables"]]))
        puntaje = float(puntajes[-1])
        res["anomalia"] = {"puntaje": round(puntaje, 4), "umbral": round(float(lof["umbral"]), 4),
                           "alerta": bool(len(puntajes) == SEGUIDAS_ANOMALIA and (puntajes >= lof["umbral"]).all()),
                           "regla": f"puntaje sobre el umbral durante {SEGUIDAS_ANOMALIA} minutos seguidos"}

        fijo = alerta_umbral_fijo(df.assign(id_simulacion=servicio))
        res["umbral_fijo"] = {"alerta": bool(fijo[-1]),
                              "regla": "p95 > 800 ms o error > 2 % durante 2 minutos seguidos"}

        if res["deteccion"]["alerta"]:
            estado = "incidente"
        elif res["anticipacion"]["alerta"] or res["anomalia"]["alerta"]:
            estado = "riesgo"
        else:
            estado = "normal"
        return {"servicio": servicio, "minuto": int(df["minuto"].iloc[-1]), "estado": estado, **res,
                "advertencias": advertencias, "version_modelos": dict(self.version)}

    # ------------------------------------------------------------------ recomendacion
    def recomendar(self, servicio, inicio, minutos, lineas_log=None):
        art = self.m["modelo_recomendador"]
        rec = art["recomendador"]
        df = pd.DataFrame([m.model_dump() for m in minutos]).set_index("minuto").sort_index()
        observados = int(min(df.index.max() - inicio + 1, art["minutos"]))
        advertencias = []
        if observados < art["minutos"]:
            advertencias.append(f"solo hay {observados} minuto(s) del incidente; el recomendador se evaluo con "
                                f"{art['minutos']} (con 1 minuto acerto el 95,9 % en prueba)")
        if df.index.min() > inicio - 5:
            advertencias.append("no llegaron los 5 minutos previos al incidente; la 'subida' se calcula con menos historia")
        s = sintomas(df, inicio, minutos=observados)
        if any(pd.isna(v) for v in s.values()):
            raise ValueError("no se pudieron calcular los sintomas del incidente")
        logs = lineas_log[:art["minutos"]] if lineas_log else None
        o = rec.recomendar(s, lineas_log=logs)
        rb = accion(o["tipo_recomendado"])
        return {"servicio": servicio, "minutos_observados": observados, "pasos": rb["pasos"],
                **{k: o[k] for k in ["codigo_runbook", "tipo_recomendado", "tipo_probable", "accion", "responsable",
                                     "prioridad", "confianza", "novedad", "distancia_vecino", "fuentes",
                                     "explicacion", "vecinos"]},
                "advertencias": advertencias}

    # ------------------------------------------------------------------ informacion
    def informacion(self):
        info = {}
        for n, a in self.m.items():
            d = dict(self.registro[n])
            if n == "modelo_recomendador":
                d.update(descripcion=a["descripcion"], k=a["k"], minutos=a["minutos"],
                         base_incidentes=a["base_incidentes"], umbral_novedad=round(a["umbral_novedad"], 4))
            else:
                d.update(descripcion=a.get("descripcion", ""), umbral=round(float(a["umbral"]), 4),
                         variables=len(a["variables"]))
            info[n] = d
        return info


def a_python(x):
    """Convierte tipos de numpy a tipos de Python para responder en JSON."""
    if isinstance(x, dict):
        return {k: a_python(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [a_python(v) for v in x]
    if isinstance(x, np.generic):
        return x.item()
    return x
