"""Datos del modulo Ventas del portal: ventas semanales de 45 tiendas (dataset Retail Data Analytics).

Lee las tablas plata que deja ventas/etl.py y arma, con filtros opcionales de tienda, tipo de tienda y
categoria (departamento), los KPIs y los conjuntos que pintan los graficos.

El pronostico (paso Ventas 2) no se calcula en la API: lo deja calculado el notebook 14 en dos tablas oro
(validacion por cortes y semana siguiente). La API solo las filtra y suma, asi que no carga ningun .joblib.
Lo mismo con las semanas anormales y los segmentos de tiendas (paso Ventas 3, notebook 15). La
clasificacion ABC-XYZ si se calcula aqui, porque depende del filtro y es una cuenta simple.
"""
import json
import os
from functools import lru_cache

import pandas as pd

from api.config import RAIZ
from ventas.etl import nombre_festivo
from ventas.segmentacion import abc_xyz

PLATA = os.path.join(RAIZ, "datos", "lake", "plata")
ORO = os.path.join(RAIZ, "datos", "lake", "oro")
CALIDAD = os.path.join(RAIZ, "ventas", "resultados", "v1_calidad.json")
RES_V3 = {"anomalias": os.path.join(RAIZ, "ventas", "resultados", "v3_anomalias.json"),
          "segmentacion": os.path.join(RAIZ, "ventas", "resultados", "v3_segmentacion.json")}
RES_ARBOL = os.path.join(RAIZ, "ventas", "resultados", "v2b_arbol.json")
NOMBRES_METODO = {"regla_20": "Regla del 20 % (año pasado)", "regla_doble": "Regla doble (en uso)",
                  "iforest": "Isolation Forest", "lof": "LOF", "combinado": "Regla doble o LOF"}
PESO_FESTIVO = 5
METODOS = ("combinado", "modelo", "ingenuo", "estacional", "media4")


def _wmae(z, col):
    w = z["festivo"].astype(bool).map({True: PESO_FESTIVO, False: 1})
    return float((w * (z["real"] - z[col]).abs()).sum() / w.sum()) if len(z) else None


def _leer_registro(nombre="modelo_pronostico_ventas"):
    try:
        from modelos.registro import leer
        ent = leer()["modelos"].get(nombre) or {}
        v = next((x for x in ent.get("versiones", []) if x["version"] == ent.get("produccion")), None)
        return {"version": v["version"], "sha256": v["sha256"][:12], "registrado": v["registrado"]} if v else None
    except (OSError, ValueError, KeyError):
        return None


class DatosVentas:
    def __init__(self, ventas=None, tiendas=None, calidad=None, validacion=None, siguiente=None, registro=None,
                 anomalias=None, segmentos=None, v3=None, arbol=None):
        if ventas is None:
            ventas = pd.read_parquet(os.path.join(PLATA, "ventas_semanal.parquet"))
            tiendas = pd.read_parquet(os.path.join(PLATA, "ventas_tiendas.parquet"))
            with open(CALIDAD, encoding="utf-8") as fh:
                calidad = json.load(fh)
            if os.path.exists(os.path.join(ORO, "ventas_pronostico_siguiente.parquet")):
                validacion = pd.read_parquet(os.path.join(ORO, "ventas_pronostico_validacion.parquet"))
                siguiente = pd.read_parquet(os.path.join(ORO, "ventas_pronostico_siguiente.parquet"))
                registro = _leer_registro()
            if arbol is None and os.path.exists(RES_ARBOL):
                with open(RES_ARBOL, encoding="utf-8") as fh:
                    r = json.load(fh)
                arbol = {k: r[k] for k in ("cortes", "promedio_cortes", "modelo_final", "reglas_profundidad_3")}
                from ventas.arbol import NOMBRES as NOMBRES_VARIABLE     # nombres en español para el portal
                arbol["importancia"] = {NOMBRES_VARIABLE.get(k, k): x for k, x in r["importancia"].items()}
                arbol["registro"] = _leer_registro("modelo_arbol_ventas")
            if os.path.exists(os.path.join(ORO, "ventas_anomalias.parquet")) and all(os.path.exists(r) for r in RES_V3.values()):
                anomalias = pd.read_parquet(os.path.join(ORO, "ventas_anomalias.parquet"))
                segmentos = pd.read_parquet(os.path.join(ORO, "ventas_segmentos_tiendas.parquet"))
                v3 = {}
                for k, ruta in RES_V3.items():
                    with open(ruta, encoding="utf-8") as fh:
                        v3[k] = json.load(fh)
                v3["registro"] = {n: _leer_registro(n) for n in ("modelo_anomalias_ventas", "modelo_segmentos_ventas")}
        tipo = tiendas.set_index("tienda")["tipo"]
        self.validacion = None if validacion is None else validacion.assign(tipo=validacion["tienda"].map(tipo))
        self.siguiente = None if siguiente is None else siguiente.assign(tipo=siguiente["tienda"].map(tipo))
        self.registro = registro
        self.arbol = arbol
        # El árbol de decisión (V2b) agrega su columna a la validación; si no se ha corrido, no aparece
        self.metodos = METODOS + (("arbol",) if self.validacion is not None and "arbol" in self.validacion else ())
        self.anomalias = None if anomalias is None else anomalias.assign(tipo=anomalias["tienda"].map(tipo))
        self.segmentos = segmentos
        self.v3 = v3
        self.tiendas = tiendas.set_index("tienda")
        self.df = ventas.merge(tiendas[["tienda", "tipo"]], on="tienda", how="left")
        self.calidad = calidad or {}
        self._opciones = {
            "tiendas": [{"tienda": int(i), "tipo": str(r.tipo), "tamano": int(r.tamano)} for i, r in self.tiendas.sort_index().iterrows()],
            "tipos": sorted(self.tiendas["tipo"].unique().tolist()),
            "categorias": sorted(self.df["categoria"].unique().tolist()),
        }
        self._cache = lru_cache(maxsize=128)(self._calcular)
        self._cache_pron = lru_cache(maxsize=128)(self._calcular_pronostico)
        self._cache_pat = lru_cache(maxsize=128)(self._calcular_patrones)

    def opciones(self):
        return self._opciones

    def resumen(self, tienda=None, tipo=None, categoria=None):
        return self._cache(tienda, tipo, categoria)

    def pronostico(self, tienda=None, tipo=None, categoria=None):
        return self._cache_pron(tienda, tipo, categoria)

    def patrones(self, tienda=None, tipo=None, categoria=None):
        return self._cache_pat(tienda, tipo, categoria)

    @staticmethod
    def _filtrar(d, tienda, tipo, categoria):
        if tienda is not None:
            d = d[d["tienda"] == tienda]
        if tipo is not None:
            d = d[d["tipo"] == tipo]
        if categoria is not None:
            d = d[d["categoria"] == categoria]
        return d

    def _calcular_pronostico(self, tienda, tipo, categoria):
        if self.validacion is None or self.siguiente is None:
            return {"disponible": False, "motivo": "Falta ejecutar el notebook analisis/14_ventas_pronostico.ipynb"}
        val = self._filtrar(self.validacion, tienda, tipo, categoria)
        sig = self._filtrar(self.siguiente, tienda, tipo, categoria)
        hist = self._filtrar(self.df, tienda, tipo, categoria).groupby("fecha")["ventas"].sum()

        cortes = []
        for nombre, z in val.groupby("corte", sort=False):
            reales = z[~z["relleno"]]
            semanal = z.groupby("fecha")[["real", *self.metodos]].sum()
            fila = {"corte": nombre, "desde": str(z["fecha"].min().date()), "hasta": str(z["fecha"].max().date()),
                    "wmae": {m: _wmae(reales, m) for m in self.metodos},
                    "semanas": {"fecha": semanal.index.strftime("%Y-%m-%d").tolist(),
                                "temporada_alta": z.groupby("fecha")["temporada_alta"].max().astype(bool).tolist(),
                                **{c: semanal[c].round(2).tolist() for c in ("real", *self.metodos)}}}
            ing = {m: fila["wmae"][m] for m in ("ingenuo", "estacional", "media4") if fila["wmae"][m] is not None}
            if ing and fila["wmae"]["combinado"] is not None:
                mejor = min(ing, key=ing.get)
                fila["mejor_ingenuo"] = mejor
                fila["mejora_vs_mejor_ingenuo"] = 1 - fila["wmae"]["combinado"] / ing[mejor] if ing[mejor] else None
            cortes.append(fila)

        fecha_sig = str(self.siguiente["fecha"].max().date())
        ultimas = hist.tail(13)
        return {
            "disponible": True, "filtros": {"tienda": tienda, "tipo": tipo, "categoria": categoria},
            "siguiente": {"fecha": fecha_sig, "series": int(len(sig)),
                          **{c: float(sig[c].sum()) for c in ("pronostico", "ingenuo", "estacional", "media4")},
                          "fuente": sig["fuente"].value_counts().to_dict()},
            "historia": {"fecha": ultimas.index.strftime("%Y-%m-%d").tolist(), "ventas": ultimas.round(2).tolist()},
            "cortes": cortes, "registro": self.registro, "arbol": self.arbol,
        }

    def _calcular_patrones(self, tienda, tipo, categoria):
        """Semanas anormales, segmentos de tiendas y ABC-XYZ (Ventas 3). El filtro de categoria no cambia
        el ABC (se clasifica entre categorias); solo marca la categoria elegida y filtra las alertas."""
        d = self._filtrar(self.df, tienda, tipo, None)
        clases = abc_xyz(d[["fecha", "categoria", "ventas", "festivo"]])
        matriz = {a: {x: {"departamentos": int(((clases["abc"] == a) & (clases["xyz"] == x)).sum()),
                          "participacion": float(clases.loc[(clases["abc"] == a) & (clases["xyz"] == x), "participacion"].sum())}
                      for x in "XYZ"} for a in "ABC"}
        abc = {"categorias": [{"categoria": k, "ventas": float(r.ventas), "participacion": float(r.participacion),
                               "acumulado": float(r.acumulado), "abc": r.abc, "xyz": r.xyz,
                               "cv": float(r.cv) if pd.notna(r.cv) and abs(r.cv) != float("inf") else None}
                              for k, r in clases.iterrows()],
               "matriz": matriz, "elegida": categoria,
               "conteo": clases["abc"].value_counts().reindex(list("ABC"), fill_value=0).to_dict()}
        if self.anomalias is None or self.segmentos is None or not self.v3:
            return {"disponible": False, "abc": abc,
                    "motivo": "Falta ejecutar el notebook analisis/15_ventas_anomalias_segmentacion.ipynb"}
        res_a, res_s = self.v3["anomalias"], self.v3["segmentacion"]
        abc["error_pronostico"] = res_s.get("error_pronostico_por_clase") if tienda is None and tipo is None else None

        an = self._filtrar(self.anomalias, tienda, tipo, None)
        al = an[an["alerta"].astype(bool)]
        if categoria is not None:
            al = al[al["departamento"] == categoria]
        semanal = an.groupby("fecha").agg(alertas=("alerta", "sum"), regla_20=("alerta_regla_20", "sum"))
        con_evento = al[al["evento"].notna()].groupby("fecha").size().reindex(semanal.index, fill_value=0)
        lista = al.sort_values("puntaje", ascending=False).head(15)
        anomalias = {
            "evaluacion": [{"metodo": m["metodo"], "nombre": NOMBRES_METODO.get(m["metodo"], m["metodo"]),
                            "recall": m["recall"], "recall_caida": m["recall_caida"], "recall_pico": m["recall_pico"],
                            "recall_quiebre": m["recall_quiebre"], "falsas_por_tienda_anio": m["falsas_por_tienda_anio"],
                            "precision": m["precision"]} for m in res_a["metodos"]],
            "metodo_produccion": res_a.get("metodo_produccion"),
            "evaluadas": int(len(an)), "alertas": int(len(al)), "alertas_regla_20": int(an["alerta_regla_20"].sum()),
            "con_evento": int(al["evento"].notna().sum()),
            "por_motivo": al["motivo"].value_counts().to_dict(),
            "semanal": {"fecha": semanal.index.strftime("%Y-%m-%d").tolist(),
                        "alertas": semanal["alertas"].astype(int).tolist(),
                        "con_evento": con_evento.astype(int).tolist(),
                        "regla_20": semanal["regla_20"].astype(int).tolist()},
            "lista": [{"tienda": int(r.tienda), "fecha": str(r.fecha.date()), "ventas": float(r.ventas),
                       "cambio_vs_esperado": float(r.esperado and r.ventas / r.esperado - 1), "puntaje": float(r.puntaje),
                       "motivo": r.motivo, "direccion": r.direccion, "departamento": r.departamento,
                       "cambio_departamento": float(r.cambio_departamento),
                       "evento": r.evento if isinstance(r.evento, str) else None}
                      for r in lista.itertuples()],
            "registro": self.v3.get("registro", {}).get("modelo_anomalias_ventas"),
        }
        if tienda is not None:   # la serie de la tienda con lo esperado y las alertas
            anomalias["tienda"] = {"fecha": an["fecha"].dt.strftime("%Y-%m-%d").tolist(),
                                   "ventas": an["ventas"].round(2).tolist(), "esperado": an["esperado"].round(2).tolist(),
                                   "alerta": an["alerta"].astype(bool).tolist()}

        sg = self.segmentos if tipo is None else self.segmentos[self.segmentos["tipo"] == tipo]
        resumen = (self.segmentos.groupby("nombre_segmento")
                   .agg(tiendas=("tienda", "size"), venta_semanal=("venta_semanal", "median"),
                        crecimiento=("crecimiento", "median"), temporada=("temporada", "median"),
                        tamano=("tamano", "median"))
                   .reset_index().sort_values("venta_semanal", ascending=False))
        cruce = pd.crosstab(self.segmentos["nombre_segmento"], self.segmentos["tipo"])
        segmentos = {
            "k": res_s["tiendas"]["k"], "silueta": res_s["tiendas"]["siluetas"][str(res_s["tiendas"]["k"])],
            "ari_frente_al_tipo": res_s["tiendas"]["ari_frente_al_tipo"],
            "resumen": [{**{k: (float(v) if isinstance(v, float) else v) for k, v in r.items()},
                         "tiendas": int(r["tiendas"]),
                         "tipos": {t: int(n) for t, n in cruce.loc[r["nombre_segmento"]].items() if n}}
                        for r in resumen.to_dict("records")],
            "tiendas": [{"tienda": int(r.tienda), "tipo": r.tipo, "tamano": int(r.tamano), "venta_semanal": float(r.venta_semanal),
                         "crecimiento": float(r.crecimiento), "temporada": float(r.temporada),
                         "segmento": r.nombre_segmento, "elegida": tienda is not None and int(r.tienda) == tienda}
                        for r in sg.itertuples()],
            "registro": self.v3.get("registro", {}).get("modelo_segmentos_ventas"),
        }
        return {"disponible": True, "filtros": {"tienda": tienda, "tipo": tipo, "categoria": categoria},
                "anomalias": anomalias, "segmentos": segmentos, "abc": abc}

    def _calcular(self, tienda, tipo, categoria):
        d = self._filtrar(self.df, tienda, tipo, categoria)

        semanal = d.groupby("fecha").agg(ventas=("ventas", "sum"), festivo=("festivo", "max")).reset_index()
        total = float(d["ventas"].sum())
        normal = semanal.loc[~semanal["festivo"], "ventas"].mean()
        normal = float(normal) if pd.notna(normal) and normal != 0 else None   # None si no hay semanas normales
        mejor = semanal.loc[semanal["ventas"].idxmax()] if len(semanal) else None

        # Crecimiento 2012 frente a 2011 en las mismas semanas del anio (2012 llega solo hasta octubre)
        sem = semanal.assign(anio=semanal["fecha"].dt.year, semana=semanal["fecha"].dt.isocalendar().week.astype(int))
        s12 = sem[sem["anio"] == 2012].set_index("semana")["ventas"]
        s11 = sem[sem["anio"] == 2011].set_index("semana")["ventas"]
        comunes = s12.index.intersection(s11.index)
        crecimiento = float(s12[comunes].sum() / s11[comunes].sum() - 1) if len(comunes) and s11[comunes].sum() else None

        def top(col, n=10, etiqueta=str):
            g = d.groupby(col)["ventas"].sum().sort_values(ascending=False)
            filas = [{"nombre": etiqueta(k), "ventas": float(v)} for k, v in g.head(n).items()]
            if len(g) > n:
                filas.append({"nombre": f"Otros ({len(g) - n})", "ventas": float(g.iloc[n:].sum())})
            return filas

        festivos = []
        for nombre, z in semanal[semanal["festivo"]].groupby(semanal["fecha"].map(nombre_festivo)):
            festivos.append({"festivo": nombre, "semanas": [str(x.date()) for x in z["fecha"]],
                             "ventas_promedio": float(z["ventas"].mean()),
                             "frente_a_normal": float(z["ventas"].mean() / normal - 1) if normal is not None else None})
        orden = ["Super Bowl", "Labor Day", "Acción de Gracias", "Navidad"]
        festivos.sort(key=lambda x: orden.index(x["festivo"]) if x["festivo"] in orden else 9)

        por_tipo = []
        for t, z in d.groupby("tipo"):
            ts = z.groupby(["tienda", "fecha"])["ventas"].sum()
            por_tipo.append({"tipo": t, "tiendas": int(z["tienda"].nunique()), "ventas": float(z["ventas"].sum()),
                             "promedio_tienda_semana": float(ts.mean()),
                             "tamano_mediano": int(self.tiendas.loc[z["tienda"].unique(), "tamano"].median())})

        return {
            "filtros": {"tienda": tienda, "tipo": tipo, "categoria": categoria},
            "kpis": {
                "ventas_total": total, "semanas": int(len(semanal)),
                "promedio_semanal": float(semanal["ventas"].mean()) if len(semanal) else None,
                "crecimiento_2012": crecimiento, "semanas_comparadas": int(len(comunes)),
                "efecto_festivo": float(semanal.loc[semanal["festivo"], "ventas"].mean() / normal - 1)
                if normal is not None and semanal["festivo"].any() else None,
                "mejor_semana": {"fecha": str(mejor["fecha"].date()), "ventas": float(mejor["ventas"])} if mejor is not None else None,
                "tiendas": int(d["tienda"].nunique()), "categorias": int(d["categoria"].nunique()),
                "filas_negativas": int((d["ventas"] < 0).sum()),
            },
            "semanal": {"fecha": semanal["fecha"].dt.strftime("%Y-%m-%d").tolist(),
                        "ventas": semanal["ventas"].round(2).tolist(), "festivo": semanal["festivo"].astype(bool).tolist()},
            "tiendas": top("tienda", etiqueta=lambda k: f"Tienda {k} ({self.tiendas.loc[k, 'tipo']})"),
            "categorias": top("categoria"),
            "festivos": festivos, "por_tipo": por_tipo,
            "calidad": {k: self.calidad.get(k) for k in (
                "filas_sales", "filas_plata", "filas_duplicadas", "festivo_vacio", "ventas_negativas", "tamano_imputado",
                "rango_fechas", "series", "series_completas", "descuentos_desde", "fuente", "generado")},
        }
