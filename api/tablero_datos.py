"""Datos para el tablero (Hito 7.2): SLIs, SLOs, alertas del modelo frente al umbral fijo y recomendaciones.

Para cada escenario (un dia simulado) se aplican los modelos a todos sus minutos, igual que si la
API hubiera recibido la telemetria minuto a minuto, y se compara contra la alerta de umbral fijo.
Los resultados se guardan en memoria (cache) porque un escenario no cambia.
"""
import json
import os
from functools import lru_cache

import numpy as np
import pandas as pd

from api.config import RAIZ
from modelos.metricas import alerta_umbral_fijo, alertas, metricas_evento
from modelos.recomendador import sintomas
from modelos.runbook import accion
from modelos.variables_temporales import construir

ORO = os.path.join(RAIZ, "datos", "lake", "oro")
SLO = {"disponibilidad_pct": 99.5, "minutos_p95_ok_pct": 99.0, "p95_ms": 800, "error_max": 0.02}


class DatosTablero:
    def __init__(self, servicio):
        self.servicio = servicio
        self.tel = pd.read_parquet(os.path.join(ORO, "telemetria_minuto.parquet"))
        self.kpi = pd.read_parquet(os.path.join(ORO, "kpi_slo_escenario.parquet"))
        with open(os.path.join(RAIZ, "modelos", "artefactos", "particion.json"), encoding="utf-8") as fh:
            conj = {e: c for c, lista in json.load(fh)["escenarios"].items() for e in lista}
        self.kpi["conjunto"] = self.kpi["id_simulacion"].map(conj).fillna("sin_particion")
        self.ids = set(self.kpi["id_simulacion"])
        self._cache = lru_cache(maxsize=32)(self._calcular)

    def escenarios(self):
        k = self.kpi.sort_values("id_simulacion")
        return [{"id": r.id_simulacion, "grupo": str(r.grupo), "conjunto": r.conjunto, "fallas": int(r.n_fallas or 0),
                 "disponibilidad_pct": round(float(r.disponibilidad_pct), 3),
                 "minutos_p95_ok_pct": round(float(r.minutos_cumplen_p95_pct), 2),
                 "presupuesto_usado_pct": round(float(r.presupuesto_error_usado_pct), 1)} for r in k.itertuples()]

    def escenario(self, esc):
        if esc not in self.ids:
            return None
        return self._cache(esc)

    # ------------------------------------------------------------------ calculo
    def _calcular(self, esc):
        m = self.servicio.m
        df = self.tel[self.tel["id_simulacion"] == esc].sort_values("minuto").reset_index(drop=True)
        df = df.astype({c: float for c in ["latencia_p95", "tasa_error", "uso_conexiones_bd", "longitud_cola"]})
        t = construir(df[["id_simulacion", "minuto", "hora", "es_quincena", "solicitudes_por_min", "latencia_media",
                          "latencia_p95", "latencia_desv", "tasa_error", "longitud_cola", "uso_conexiones_bd"]])
        det, ant = m["modelo_deteccion_temporal"], m["modelo_anticipacion"]
        p_det = det["modelo"].predict_proba(t[det["variables"]])[:, 1]
        p_ant = ant["modelo"].predict_proba(t[ant["variables"]])[:, 1]
        a_det = alertas(df, p_det >= det["umbral"])
        a_mod = alertas(df, (p_det >= det["umbral"]) | (p_ant >= ant["umbral"]))
        a_fijo = alerta_umbral_fijo(df)

        etiquetas = df.assign(incidente_actual=df["incidente_actual"].astype(int),
                              incidente_5min=df["incidente_5min"].astype(int),
                              id_falla=df["id_falla"].fillna(0).astype(int))
        metricas = {n: _limpiar(metricas_evento(etiquetas, a)) for n, a in
                    [("umbral_fijo", a_fijo), ("deteccion", a_det), ("modelo_combinado", a_mod)]}

        # SLIs del dia
        errores = (df["tasa_error"] * df["solicitudes_por_min"]).sum()
        disp = 100 * (1 - errores / df["solicitudes_por_min"].sum())
        p95_ok = 100 * (df["latencia_p95"] <= SLO["p95_ms"]).mean()
        slis = {"disponibilidad_pct": round(float(disp), 3), "minutos_p95_ok_pct": round(float(p95_ok), 2),
                "presupuesto_usado_pct": round(float((100 - disp) / (100 - SLO["disponibilidad_pct"]) * 100), 1),
                "minutos_incidente": int(df["incidente_actual"].sum()),
                "cumple_disponibilidad": bool(disp >= SLO["disponibilidad_pct"]),
                "cumple_latencia": bool(p95_ok >= SLO["minutos_p95_ok_pct"])}

        incidentes = self._incidentes(df, a_fijo, a_mod)
        serie = pd.DataFrame({
            "minuto": df["minuto"].astype(int), "p95": df["latencia_p95"].round(1), "error": df["tasa_error"].round(4),
            "solicitudes": df["solicitudes_por_min"].astype(int), "pool": df["uso_conexiones_bd"].round(3),
            "incidente": df["incidente_actual"].astype(int), "p_det": np.round(p_det, 4), "p_ant": np.round(p_ant, 4),
            "alerta_modelo": a_mod.astype(int), "alerta_umbral": a_fijo.astype(int)})
        k = self.kpi[self.kpi["id_simulacion"] == esc].iloc[0]
        return {"id": esc, "grupo": str(k["grupo"]), "conjunto": k["conjunto"], "slo": SLO, "slis": slis,
                "metricas": metricas, "incidentes": incidentes,
                "umbrales": {"deteccion": float(det["umbral"]), "anticipacion": float(ant["umbral"])},
                "serie": {c: serie[c].tolist() for c in serie.columns}}

    def _incidentes(self, df, a_fijo, a_mod):
        rec = self.servicio.m["modelo_recomendador"]["recomendador"]
        tel = df.set_index("minuto")
        filas = []
        for idf, z in df[df["id_falla"].fillna(0) > 0].groupby("id_falla"):
            ini, fin = int(z["minuto"].min()), int(z["minuto"].max())
            ventana = df["minuto"].between(ini - 5, fin).to_numpy()

            def primera(a):
                idx = np.flatnonzero(a & ventana)
                return int(df["minuto"].iloc[idx[0]] - ini + 1) if len(idx) else None

            s = sintomas(tel, ini, fin + 1, minutos=3)
            o = rec.recomendar(s)
            filas.append({"id_falla": int(idf), "tipo": str(z["tipo_falla"].iloc[0]), "inicio": ini, "fin": fin,
                          "duracion_min": fin - ini + 1, "mttd_umbral": primera(a_fijo), "mttd_modelo": primera(a_mod),
                          "runbook": o["codigo_runbook"], "tipo_recomendado": o["tipo_recomendado"],
                          "accion": o["accion"], "pasos": accion(o["tipo_recomendado"])["pasos"],
                          "responsable": o["responsable"], "confianza": o["confianza"], "novedad": o["novedad"]})
        return filas


def _limpiar(d):
    return {k: (None if isinstance(v, float) and np.isnan(v) else (round(float(v), 3) if isinstance(v, (float, np.floating)) else int(v)))
            for k, v in d.items()}
