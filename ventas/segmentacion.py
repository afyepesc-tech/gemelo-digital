"""Modulo Ventas, paso 3b: segmentacion de tiendas y departamentos, y clasificacion ABC-XYZ.

Resultado en corto: las tiendas no forman grupos marcados (la silueta elige k = 2: tiendas pequenas
frente al resto) y en departamentos k-means solo aparta los marginales. La clasificacion ABC-XYZ, en
cambio, si sirve: el error del pronostico crece de A a C y de X a Z.

Preguntas:
  1. Las tiendas se agrupan solas por como venden (tamano, crecimiento, temporada, mezcla de
     departamentos)? Los grupos repiten los tipos A, B y C del dataset o dicen algo nuevo? Es la
     hipotesis H3 del proyecto llevada a las ventas.
  2. Que departamentos concentran la venta (ABC) y cuales son estables o erraticos (XYZ)? El error del
     pronostico del paso V2 depende de esa clase?

ABC: se ordenan las categorias de mayor a menor venta; A es el grupo que suma el primer 80 %, B el
siguiente 15 % y C el ultimo 5 %. XYZ: coeficiente de variacion (desviacion / media) de la venta semanal:
X hasta 0,25 (estable), Y hasta 0,5 y Z mas de 0,5 o media <= 0 (erratica).
Las funciones abc_xyz() y perfil de categorias reciben el formato minimo (fecha, categoria, ventas), asi
que sirven tambien para el archivo de un negocio pequeno (paso V4).

Uso: python -m ventas.segmentacion   (o el notebook analisis/15_ventas_anomalias_segmentacion.ipynb)
"""
import json
import os
from datetime import datetime

import joblib
import numpy as np
import pandas as pd

LAGO = os.path.join("datos", "lake")
RESULTADOS = os.path.join("ventas", "resultados")
ARTEFACTO = os.path.join("modelos", "artefactos", "modelo_segmentos_ventas.joblib")
SEMILLA = 42
LIMITES_ABC = (0.80, 0.95)
LIMITES_XYZ = (0.25, 0.50)
K_RANGO = range(2, 9)
VARS_TIENDA = ["log_venta_semanal", "log_tamano", "crecimiento", "volatilidad", "temporada", "efecto_festivo",
               "departamentos", "mezcla_1", "mezcla_2"]
VARS_DEPTO = ["log_venta_semanal", "crecimiento", "volatilidad", "temporada", "efecto_festivo", "cobertura"]


# ----------------------------------------------------------------------------- perfiles
def _semanal(df, por):
    """Venta semanal por grupo con todas las semanas (0 si no vendio)."""
    return df.groupby([por, "fecha"])["ventas"].sum().unstack(fill_value=0.0)


def _rasgos(w, festivo):
    """Rasgos de cada fila de una matriz grupo x semana."""
    f = w.columns
    temporada = (f.month == 12) | ((f.month == 11) & (f.day >= 20))
    media = w.mean(axis=1)
    resto = w.loc[:, ~temporada & ~festivo].mean(axis=1)
    # Crecimiento: las semanas de 2012 frente a las mismas 52 semanas antes
    n12 = int((f.year == 2012).sum())
    cre = w.iloc[:, -n12:].sum(axis=1).values / np.where(w.iloc[:, -n12 - 52:-52].sum(axis=1).values > 0,
                                                         w.iloc[:, -n12 - 52:-52].sum(axis=1).values, np.nan) - 1
    return pd.DataFrame({
        "venta_semanal": media,
        "log_venta_semanal": np.log10(media.clip(lower=1)),
        "crecimiento": cre,
        "volatilidad": w.loc[:, ~temporada].std(axis=1) / resto.where(resto > 0),
        "temporada": w.loc[:, temporada].mean(axis=1) / resto.where(resto > 0) - 1,
        "efecto_festivo": w.loc[:, festivo & ~temporada].mean(axis=1) / resto.where(resto > 0) - 1,
    }, index=w.index)


def _festivo(v, semanas):
    fs = v.groupby("fecha")["festivo"].max().reindex(semanas).fillna(False).astype(bool)
    return fs.to_numpy()


def perfil_tiendas(v, ti):
    from sklearn.decomposition import PCA
    w = _semanal(v, "tienda")
    p = _rasgos(w, _festivo(v, w.columns))
    p = p.join(ti.set_index("tienda")[["tipo", "tamano"]])
    p["log_tamano"] = np.log10(p["tamano"])
    p["departamentos"] = v[v["ventas"] > 0].groupby("tienda")["categoria"].nunique()
    # Mezcla: participacion de cada departamento en la venta de la tienda, resumida con PCA en 2 ejes
    part = v.groupby(["tienda", "categoria"])["ventas"].sum().clip(lower=0).unstack(fill_value=0.0)
    part = part.div(part.sum(axis=1), axis=0)
    pca = PCA(n_components=2, random_state=SEMILLA).fit(part)
    ejes = pca.transform(part)
    p["mezcla_1"], p["mezcla_2"] = ejes[:, 0], ejes[:, 1]
    cargas = pd.DataFrame(pca.components_.T, index=part.columns, columns=["mezcla_1", "mezcla_2"])
    return p, {"varianza_explicada": pca.explained_variance_ratio_.round(4).tolist(),
               "cargas_mezcla_1": cargas["mezcla_1"].sort_values().iloc[[0, 1, 2, -3, -2, -1]].round(3).to_dict(),
               "cargas_mezcla_2": cargas["mezcla_2"].sort_values().iloc[[0, 1, 2, -3, -2, -1]].round(3).to_dict()}


def perfil_categorias(df):
    """Perfil de cada categoria desde el formato minimo (sirve para cualquier negocio)."""
    w = _semanal(df, "categoria")
    fest = _festivo(df, w.columns) if "festivo" in df else np.zeros(len(w.columns), bool)
    p = _rasgos(w, fest)
    total = w.sum(axis=1)
    p["ventas"] = total
    p["participacion"] = total / total.sum()
    if "tienda" in df:
        p["cobertura"] = df[df["ventas"] > 0].groupby("categoria")["tienda"].nunique() / df["tienda"].nunique()
    p["cv"] = w.std(axis=1) / w.mean(axis=1)
    return p


def abc_xyz(df=None, perfil=None, limites_abc=LIMITES_ABC, limites_xyz=LIMITES_XYZ):
    p = perfil_categorias(df) if perfil is None else perfil.copy()
    p = p.sort_values("ventas", ascending=False)
    antes = p["participacion"].cumsum() - p["participacion"]
    p["acumulado"] = p["participacion"].cumsum()
    p["abc"] = np.where(antes < limites_abc[0], "A", np.where(antes < limites_abc[1], "B", "C"))
    cv = p["cv"].where(p["ventas"] > 0, np.inf)
    p["xyz"] = np.where(cv <= limites_xyz[0], "X", np.where(cv <= limites_xyz[1], "Y", "Z"))
    p["clase"] = p["abc"] + p["xyz"]
    return p


# ----------------------------------------------------------------------------- k-means
def segmentar(p, variables, k_rango=K_RANGO):
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    from sklearn.preprocessing import StandardScaler

    x = p[variables].fillna(p[variables].median())
    esc = StandardScaler().fit(x)
    z = esc.transform(x)
    siluetas, modelos = {}, {}
    for k in k_rango:
        km = KMeans(n_clusters=k, n_init=20, random_state=SEMILLA).fit(z)
        siluetas[k] = float(silhouette_score(z, km.labels_))
        modelos[k] = km
    k = max(siluetas, key=siluetas.get)
    return {"k": k, "siluetas": siluetas, "kmeans": modelos[k], "escalado": esc, "variables": variables,
            "etiquetas": pd.Series(modelos[k].labels_, index=p.index, name="segmento"), "z": z}


def nombrar_tiendas(p, seg):
    """Nombre corto de cada segmento a partir de su perfil medio frente al de toda la cadena."""
    g = p.assign(segmento=seg).groupby("segmento")
    m = g[["venta_semanal", "crecimiento", "temporada", "volatilidad"]].median()
    total = p[["venta_semanal", "crecimiento", "temporada", "volatilidad"]].median()
    nombres = {}
    for s, r in m.iterrows():
        x = r["venta_semanal"] / total["venta_semanal"]
        tam = ("grandes" if x > 1.5 else "grandes y medianas" if x > 1.1 else "medianas" if x >= 0.7 else "pequeñas")
        rasgo = []
        if r["crecimiento"] > total["crecimiento"] + 0.03:
            rasgo.append("en crecimiento")
        elif r["crecimiento"] < total["crecimiento"] - 0.03:
            rasgo.append("en caída")
        if r["temporada"] > total["temporada"] + 0.05:
            rasgo.append("muy navideñas")
        elif r["temporada"] < total["temporada"] - 0.05:
            rasgo.append("poco navideñas")
        nombres[s] = f"Tiendas {tam}" + (" " + " y ".join(rasgo) if rasgo else " estables")
    # Si dos segmentos quedan con el mismo nombre se numeran
    vistos = {}
    for s in sorted(nombres):
        n = nombres[s]
        vistos[n] = vistos.get(n, 0) + 1
        if list(nombres.values()).count(n) > 1:
            nombres[s] = f"{n} ({vistos[n]})"
    return nombres


# ----------------------------------------------------------------------------- pronostico por clase
def error_por_clase(clases, validacion=None):
    """Error relativo del pronostico V2 (sistema combinado y mejor regla) por clase ABC y XYZ.
    WMAE relativo = suma de errores ponderados / suma de ventas ponderadas."""
    if validacion is None:
        ruta = os.path.join(LAGO, "oro", "ventas_pronostico_validacion.parquet")
        if not os.path.exists(ruta):
            return None
        validacion = pd.read_parquet(ruta)
    z = validacion[~validacion["relleno"]].merge(clases[["abc", "xyz"]], left_on="categoria", right_index=True)
    w = np.where(z["festivo"].astype(bool), 5, 1)
    filas = []
    for col in ("abc", "xyz"):
        for c, g in z.assign(w=w).groupby(col):
            den = float((g["w"] * g["real"].abs()).sum())
            r = {"grupo": col.upper(), "clase": c, "filas": int(len(g)),
                 "combinado": float((g["w"] * (g["real"] - g["combinado"]).abs()).sum() / den)}
            for m in ("ingenuo", "estacional", "media4"):
                r[m] = float((g["w"] * (g["real"] - g[m]).abs()).sum() / den)
            r["mejor_regla"] = min(r["ingenuo"], r["estacional"], r["media4"])
            r["mejora"] = 1 - r["combinado"] / r["mejor_regla"]
            filas.append(r)
    return pd.DataFrame(filas)


# ----------------------------------------------------------------------------- todo
def ejecutar(informar=print):
    from sklearn.metrics import adjusted_rand_score

    v = pd.read_parquet(os.path.join(LAGO, "plata", "ventas_semanal.parquet"))
    ti = pd.read_parquet(os.path.join(LAGO, "plata", "ventas_tiendas.parquet"))

    pt, pca = perfil_tiendas(v, ti)
    st = segmentar(pt, VARS_TIENDA)
    nt = nombrar_tiendas(pt, st["etiquetas"])
    pt["segmento"] = st["etiquetas"]
    pt["nombre_segmento"] = pt["segmento"].map(nt)
    ari = adjusted_rand_score(pt["tipo"], pt["segmento"])
    informar(f"Tiendas: k={st['k']}  silueta={st['siluetas'][st['k']]:.3f}  ARI frente al tipo={ari:.3f}")

    # Departamentos: k-means con los rasgos recortados al percentil 5-95 (sin recorte, dos departamentos
    # navidenos extremos forman un grupo y el resto otro). Aun asi solo separa los departamentos
    # marginales; por eso en el portal se usa la clasificacion ABC-XYZ.
    pc = abc_xyz(v)
    xd = pc[VARS_DEPTO].clip(pc[VARS_DEPTO].quantile(0.05), pc[VARS_DEPTO].quantile(0.95), axis=1)
    sd = segmentar(xd, VARS_DEPTO)
    pc["segmento_kmeans"] = sd["etiquetas"]
    chico = pc.groupby("segmento_kmeans")["participacion"].sum().idxmin()
    nd = {int(g): ("Marginales" if g == chico else f"Grupo {g}") for g in range(sd["k"])}
    informar(f"Departamentos: k={sd['k']}  silueta={sd['siluetas'][sd['k']]:.3f}")
    err = error_por_clase(pc)

    # ABC por tienda: los departamentos A de cada tienda (lo que veria el dueno de una sola tienda)
    abc_t = pd.concat([abc_xyz(g).assign(tienda=t) for t, g in v.groupby("tienda")])
    guardar(pt, pca, st, nt, ari, pc, sd, nd, err, abc_t)
    return pt, pca, st, nt, ari, pc, sd, nd, err, abc_t


def guardar(pt, pca, st, nt, ari, pc, sd, nd, err, abc_t):
    art = {"modelo": {"tiendas": {k: st[k] for k in ("kmeans", "escalado", "variables")},
                      "departamentos": {k: sd[k] for k in ("kmeans", "escalado", "variables")}},
           "variables": {"tiendas": VARS_TIENDA, "departamentos": VARS_DEPTO},
           "nombres": {"tiendas": nt, "departamentos": nd},
           "limites": {"abc": LIMITES_ABC, "xyz": LIMITES_XYZ},
           "descripcion": "k-means de tiendas (9 rasgos) y de departamentos (6 rasgos), k por silueta; "
                          "clasificacion ABC (80/95 %) y XYZ (CV 0,25/0,5)."}
    joblib.dump(art, ARTEFACTO)

    oro = os.path.join(LAGO, "oro")
    t = pt.reset_index().rename(columns={"index": "tienda"})
    t.to_parquet(os.path.join(oro, "ventas_segmentos_tiendas.parquet"), index=False)
    c = pc.reset_index().rename(columns={"index": "categoria"})
    c.to_parquet(os.path.join(oro, "ventas_segmentos_departamentos.parquet"), index=False)
    abc_t[["tienda", "ventas", "participacion", "abc", "xyz", "clase"]].reset_index().rename(
        columns={"index": "categoria"}).to_parquet(os.path.join(oro, "ventas_abc_tienda.parquet"), index=False)

    resumen_t = pt.groupby(["segmento", "nombre_segmento"]).agg(
        tiendas=("tipo", "size"), tipos=("tipo", lambda x: x.value_counts().to_dict()),
        venta_semanal=("venta_semanal", "median"), crecimiento=("crecimiento", "median"),
        temporada=("temporada", "median"), volatilidad=("volatilidad", "median")).reset_index()
    resumen_d = pc.groupby("segmento_kmeans").agg(
        departamentos=("ventas", "size"), participacion=("participacion", "sum"),
        venta_semanal=("venta_semanal", "median"), crecimiento=("crecimiento", "median"),
        cobertura=("cobertura", "median")).reset_index()
    a_por_tienda = abc_t[abc_t["abc"] == "A"].groupby("tienda").size()
    res = {
        "tiendas": {"k": st["k"], "siluetas": {str(k): round(s, 4) for k, s in st["siluetas"].items()},
                    "ari_frente_al_tipo": round(float(ari), 4),
                    "cruce_tipo_segmento": pd.crosstab(pt["tipo"], pt["nombre_segmento"]).to_dict(),
                    "segmentos": json.loads(resumen_t.to_json(orient="records")), "pca_mezcla": pca},
        "tiendas_que_no_siguen_su_tipo": json.loads(pt[(pt["tipo"] != "C") & (pt["segmento"] == pt.loc[pt["tipo"] == "C", "segmento"].mode()[0])]
                                                    [["tipo", "tamano", "venta_semanal"]].reset_index().to_json(orient="records")),
        "departamentos": {"k": sd["k"], "nota": "k-means solo separa los departamentos marginales; se usa ABC-XYZ", "siluetas": {str(k): round(s, 4) for k, s in sd["siluetas"].items()},
                          "segmentos": json.loads(resumen_d.to_json(orient="records"))},
        "abc_xyz": {"limites_abc": LIMITES_ABC, "limites_xyz": LIMITES_XYZ,
                    "conteo_abc": pc["abc"].value_counts().sort_index().to_dict(),
                    "participacion_abc": pc.groupby("abc")["participacion"].sum().round(4).to_dict(),
                    "conteo_xyz": pc["xyz"].value_counts().sort_index().to_dict(),
                    "matriz": pd.crosstab(pc["abc"], pc["xyz"]).to_dict(),
                    "departamentos_a_por_tienda": {"min": int(a_por_tienda.min()), "mediana": float(a_por_tienda.median()),
                                                   "max": int(a_por_tienda.max())}},
        "error_pronostico_por_clase": None if err is None else json.loads(err.round(4).to_json(orient="records")),
        "generado": datetime.now().isoformat(timespec="seconds"),
    }
    os.makedirs(RESULTADOS, exist_ok=True)
    with open(os.path.join(RESULTADOS, "v3_segmentacion.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2, default=str)
    return res


if __name__ == "__main__":
    ejecutar()
