"""Datos del modulo Ventas del portal: ventas semanales de 45 tiendas (dataset Retail Data Analytics).

Lee las tablas plata que deja ventas/etl.py y arma, con filtros opcionales de tienda, tipo de tienda y
categoria (departamento), los KPIs y los conjuntos que pintan los graficos.

El pronostico (paso Ventas 2) no se calcula en la API: lo deja calculado el notebook 14 en dos tablas oro
(validacion por cortes y semana siguiente). La API solo las filtra y suma, asi que no carga ningun .joblib.
"""
import json
import os
from functools import lru_cache

import pandas as pd

from api.config import RAIZ
from ventas.etl import nombre_festivo

PLATA = os.path.join(RAIZ, "datos", "lake", "plata")
ORO = os.path.join(RAIZ, "datos", "lake", "oro")
CALIDAD = os.path.join(RAIZ, "ventas", "resultados", "v1_calidad.json")
PESO_FESTIVO = 5
METODOS = ("combinado", "modelo", "ingenuo", "estacional", "media4")


def _wmae(z, col):
    w = z["festivo"].astype(bool).map({True: PESO_FESTIVO, False: 1})
    return float((w * (z["real"] - z[col]).abs()).sum() / w.sum()) if len(z) else None


def _leer_registro():
    try:
        from modelos.registro import leer
        ent = leer()["modelos"].get("modelo_pronostico_ventas") or {}
        v = next((x for x in ent.get("versiones", []) if x["version"] == ent.get("produccion")), None)
        return {"version": v["version"], "sha256": v["sha256"][:12], "registrado": v["registrado"]} if v else None
    except (OSError, ValueError, KeyError):
        return None


class DatosVentas:
    def __init__(self, ventas=None, tiendas=None, calidad=None, validacion=None, siguiente=None, registro=None):
        if ventas is None:
            ventas = pd.read_parquet(os.path.join(PLATA, "ventas_semanal.parquet"))
            tiendas = pd.read_parquet(os.path.join(PLATA, "ventas_tiendas.parquet"))
            with open(CALIDAD, encoding="utf-8") as fh:
                calidad = json.load(fh)
            if os.path.exists(os.path.join(ORO, "ventas_pronostico_siguiente.parquet")):
                validacion = pd.read_parquet(os.path.join(ORO, "ventas_pronostico_validacion.parquet"))
                siguiente = pd.read_parquet(os.path.join(ORO, "ventas_pronostico_siguiente.parquet"))
                registro = _leer_registro()
        tipo = tiendas.set_index("tienda")["tipo"]
        self.validacion = None if validacion is None else validacion.assign(tipo=validacion["tienda"].map(tipo))
        self.siguiente = None if siguiente is None else siguiente.assign(tipo=siguiente["tienda"].map(tipo))
        self.registro = registro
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

    def opciones(self):
        return self._opciones

    def resumen(self, tienda=None, tipo=None, categoria=None):
        return self._cache(tienda, tipo, categoria)

    def pronostico(self, tienda=None, tipo=None, categoria=None):
        return self._cache_pron(tienda, tipo, categoria)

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
            semanal = z.groupby("fecha")[["real", *METODOS]].sum()
            fila = {"corte": nombre, "desde": str(z["fecha"].min().date()), "hasta": str(z["fecha"].max().date()),
                    "wmae": {m: _wmae(reales, m) for m in METODOS},
                    "semanas": {"fecha": semanal.index.strftime("%Y-%m-%d").tolist(),
                                "temporada_alta": z.groupby("fecha")["temporada_alta"].max().astype(bool).tolist(),
                                **{c: semanal[c].round(2).tolist() for c in ("real", *METODOS)}}}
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
            "cortes": cortes, "registro": self.registro,
        }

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
