"""Registro de modelos (Hito 7.3, MLOps).

Cada modelo entrenado queda registrado con:
  - version (semantica) e historial: si el archivo cambia, se crea una version nueva
  - huella SHA-256 del artefacto (.joblib): identifica exactamente que archivo esta en uso
  - huella de los datos de entrenamiento (SHA-256 de las tablas oro y de la particion)
  - commit de git del codigo y versiones de las librerias
  - metricas en prueba y en escenarios no vistos (recalculadas aqui, no copiadas a mano)
  - estado: produccion | componente | archivado | experimento

El registro es un JSON versionado en git (modelos/registro/registro_modelos.json). La API lo usa
para verificar la huella de cada modelo ANTES de cargarlo: un .joblib es un pickle y cargarlo
ejecuta codigo, asi que un archivo cambiado o desconocido no se carga.

Uso (desde la raiz del proyecto):
    python -m modelos.registro registrar --nota "texto"   # registra o actualiza versiones
    python -m modelos.registro verificar                  # compara artefactos con el registro
    python -m modelos.registro promover <modelo> <version>
    python -m modelos.registro recalcular <modelo>
    python -m modelos.registro retirar <modelo> <version> --motivo "texto"
    python -m modelos.registro listar
"""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARTEFACTOS = os.path.join(RAIZ, "modelos", "artefactos")
RESULTADOS = os.path.join(RAIZ, "modelos", "resultados")
REGISTRO = os.path.join(RAIZ, "modelos", "registro", "registro_modelos.json")
LAGO = os.path.join(RAIZ, "datos", "lake")

# Catalogo: que es cada artefacto, de donde sale y que datos uso para entrenar.
CATALOGO = {
    "modelo_deteccion_temporal": {
        "estado": "produccion", "hito": 5, "notebook": "analisis/09_anticipacion.ipynb",
        "tarea": "Deteccion: hay incidente en este minuto (incidente_actual)",
        "datos": ["oro/modelado_temporal/entrenamiento.parquet", "oro/modelado_temporal/validacion.parquet"],
        "evaluar": "clasificador_temporal"},
    "modelo_anticipacion": {
        "estado": "produccion", "hito": 5, "notebook": "analisis/09_anticipacion.ipynb",
        "tarea": "Anticipacion: empieza un incidente en los proximos 5 minutos (incidente_5min)",
        "datos": ["oro/modelado_temporal/entrenamiento.parquet", "oro/modelado_temporal/validacion.parquet"],
        "evaluar": "clasificador_temporal"},
    "modelo_lof": {
        "estado": "produccion", "hito": 4, "notebook": "analisis/06_anomalias.ipynb",
        "tarea": "Anomalias: red de seguridad para fallas nunca vistas (entrenado solo con trafico normal)",
        "datos": ["oro/modelado/entrenamiento.parquet"], "evaluar": "anomalia"},
    "modelo_recomendador": {
        "estado": "produccion", "hito": 6, "notebook": "analisis/13_recomendador.ipynb",
        "tarea": "Recomendacion de la accion del runbook (k vecinos + reglas + k-means + logs)",
        "datos": ["oro/telemetria_minuto.parquet", "plata/fallas.parquet"], "evaluar": "recomendador"},
    "modelo_kmeans_incidentes": {
        "estado": "componente", "hito": 4, "notebook": "analisis/07_pca_clustering.ipynb",
        "tarea": "Agrupamiento de incidentes por sintomas (lo usa el recomendador)",
        "datos": ["oro/incidentes.parquet"], "evaluar": "resultados:h4_clustering"},
    "modelo_logs_nlp": {
        "estado": "componente", "hito": 5, "notebook": "analisis/11_logs_nlp.ipynb",
        "tarea": "Tipo de falla a partir de los logs (TF-IDF + regresion logistica; lo usa el recomendador)",
        "datos": ["simulacion propia del notebook 11 (semillas 8000+)"], "evaluar": "resultados:h5_logs_nlp"},
    "escalador": {
        "estado": "componente", "hito": 3, "notebook": "analisis/03_modelos_regresion.ipynb",
        "tarea": "Estandarizacion de las 9 variables base (lo usa LOF)",
        "datos": ["oro/modelado/entrenamiento.parquet"], "evaluar": None},
    "modelo_xgboost": {
        "estado": "archivado", "hito": 3, "notebook": "analisis/04_modelos_arboles.ipynb",
        "tarea": "Deteccion con 9 variables (reemplazado por el modelo temporal: menos falsas alarmas)",
        "datos": ["oro/modelado/entrenamiento.parquet", "oro/modelado/validacion.parquet"], "evaluar": "clasificador_base"},
    "modelo_random": {
        "estado": "archivado", "hito": 3, "notebook": "analisis/04_modelos_arboles.ipynb",
        "tarea": "Deteccion con Random Forest (9 variables)",
        "datos": ["oro/modelado/entrenamiento.parquet", "oro/modelado/validacion.parquet"], "evaluar": "clasificador_base"},
    "modelo_arbol": {
        "estado": "archivado", "hito": 3, "notebook": "analisis/04_modelos_arboles.ipynb",
        "tarea": "Deteccion con arbol de decision (9 variables)",
        "datos": ["oro/modelado/entrenamiento.parquet", "oro/modelado/validacion.parquet"], "evaluar": "clasificador_base"},
    "modelo_logistica": {
        "estado": "archivado", "hito": 3, "notebook": "analisis/03_modelos_regresion.ipynb",
        "tarea": "Deteccion con regresion logistica regularizada (9 variables)",
        "datos": ["oro/modelado/entrenamiento.parquet", "oro/modelado/validacion.parquet"], "evaluar": "clasificador_base"},
    "modelo_isolation_forest": {
        "estado": "archivado", "hito": 4, "notebook": "analisis/06_anomalias.ipynb",
        "tarea": "Anomalias con Isolation Forest (descartado en el simulador: 57 % de fallas)",
        "datos": ["oro/modelado/entrenamiento.parquet"], "evaluar": "anomalia"},
    "modelo_pronostico_ventas": {
        "estado": "produccion", "hito": "V2", "notebook": "analisis/14_ventas_pronostico.ipynb",
        "tarea": "Ventas: venta de la semana siguiente por tienda y departamento (sistema combinado con la regla estacional en temporada alta)",
        "datos": ["plata/ventas_semanal.parquet", "plata/ventas_contexto.parquet", "plata/ventas_tiendas.parquet"],
        "evaluar": "ventas:v2_pronostico"},
    "modelo_anomalias_ventas": {
        "estado": "produccion", "hito": "V3", "notebook": "analisis/15_ventas_anomalias_segmentacion.ipynb",
        "tarea": "Ventas: semanas anormales por tienda (regla doble con escala robusta y cambio de mezcla; IF y LOF de comparacion)",
        "datos": ["plata/ventas_semanal.parquet"], "evaluar": "ventas:v3_anomalias"},
    "modelo_segmentos_ventas": {
        "estado": "produccion", "hito": "V3", "notebook": "analisis/15_ventas_anomalias_segmentacion.ipynb",
        "tarea": "Ventas: segmentos de tiendas (k-means) y clasificacion ABC-XYZ de departamentos",
        "datos": ["plata/ventas_semanal.parquet", "plata/ventas_tiendas.parquet"], "evaluar": "ventas:v3_segmentacion"},
    "modelo_arbol_ventas": {
        "estado": "componente", "hito": "V2b", "notebook": "analisis/16_ventas_arbol.ipynb",
        "tarea": "Ventas: arbol de decision (supervisado) para la venta de la semana siguiente; se compara con XGBoost y "
                 "su version de profundidad 3 explica el pronostico con reglas en el portal",
        "datos": ["plata/ventas_semanal.parquet", "plata/ventas_contexto.parquet", "plata/ventas_tiendas.parquet"],
        "evaluar": "ventas:v2b_arbol"},
    "modelo_regresion_latencia": {
        "estado": "experimento", "hito": 3, "notebook": "analisis/03_modelos_regresion.ipynb",
        "tarea": "Regresion de la latencia p95 (ejercicio de regresion regularizada)",
        "datos": ["oro/modelado/entrenamiento.parquet"], "evaluar": "resultados:h3_regresion"},
}
COMPARTIDOS = ["modelos/artefactos/particion.json", "modelos/artefactos/variables_temporales.json"]


# ----------------------------------------------------------------------------- huellas
def sha256(ruta, corto=False):
    h = hashlib.sha256()
    with open(ruta, "rb") as fh:
        for bloque in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()[:16] if corto else h.hexdigest()


def huella_datos(fuentes):
    """SHA-256 de cada archivo de datos usado + el SHA combinado (la 'huella de datos' del modelo)."""
    archivos = {}
    for f in fuentes:
        r = os.path.join(LAGO, f)
        if os.path.exists(r):
            archivos[f] = sha256(r, corto=True)
    for f in COMPARTIDOS:
        archivos[f] = sha256(os.path.join(RAIZ, f), corto=True)
    combinado = hashlib.sha256(json.dumps(archivos, sort_keys=True).encode()).hexdigest()[:16]
    manifiesto = os.path.join(LAGO, "_manifiesto.json")
    ejecucion = json.load(open(manifiesto, encoding="utf-8")).get("ejecucion") if os.path.exists(manifiesto) else None
    return {"combinado": combinado, "archivos": archivos, "ejecucion_lakehouse": ejecucion,
            "semillas": {"simulador": 2026, "particion": 42}}


def entorno():
    import importlib.metadata as md
    libs = {}
    for p in ["scikit-learn", "xgboost", "pandas", "numpy", "joblib"]:
        try:
            libs[p] = md.version(p)
        except md.PackageNotFoundError:
            pass
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, capture_output=True, text=True).stdout.strip()
        sucio = bool(subprocess.run(["git", "status", "--porcelain"], cwd=RAIZ, capture_output=True, text=True).stdout.strip())
    except OSError:
        commit, sucio = None, None
    return {"python": platform.python_version(), "librerias": libs, "git_commit": commit, "git_cambios_sin_commit": sucio}


# ----------------------------------------------------------------------------- metricas
def _r(d):
    return {k: (None if v != v else round(float(v), 4)) if isinstance(v, float) else v for k, v in d.items()}


def metricas(nombre, art, tipo):
    """Recalcula las metricas del modelo en prueba y en no vistos (o las lee del JSON de resultados)."""
    import numpy as np
    import pandas as pd
    from sklearn.metrics import average_precision_score
    from modelos.metricas import SEGUIDAS_ANOMALIA, alertas, metricas_evento

    if tipo is None:
        return {}
    if tipo.startswith("ventas:"):
        archivo = tipo.split(":")[1]
        r = json.load(open(os.path.join(RAIZ, "ventas", "resultados", f"{archivo}.json"), encoding="utf-8"))
        if archivo == "v3_anomalias":
            m = {x["metodo"]: x for x in r["metodos"]}[r["metodo_produccion"]]
            return {"fuente": f"ventas/resultados/{archivo}.json", "evaluacion": r["evaluacion"],
                    "metodo": r["metodo_produccion"], "recall_inyectadas": round(m["recall"], 4),
                    "precision": round(m["precision"], 4), "falsas_por_tienda_anio": round(m["falsas_por_tienda_anio"], 4),
                    "alertas_reales": r["semanas_reales"]["alertas"]}
        if archivo == "v3_segmentacion":
            return {"fuente": f"ventas/resultados/{archivo}.json", "k_tiendas": r["tiendas"]["k"],
                    "silueta_tiendas": r["tiendas"]["siluetas"][str(r["tiendas"]["k"])],
                    "ari_frente_al_tipo": r["tiendas"]["ari_frente_al_tipo"],
                    "conteo_abc": r["abc_xyz"]["conteo_abc"], "conteo_xyz": r["abc_xyz"]["conteo_xyz"]}
        return {"fuente": f"ventas/resultados/{archivo}.json", "metrica": r["metrica"],
                "wmae_promedio_cortes": r["promedio_cortes"],
                "mejora_vs_mejor_ingenuo": r["mejora_promedio_vs_mejor_ingenuo"],
                "cortes": [{k: (round(c[k], 4) if isinstance(c[k], float) else c[k]) for k in
                            ("corte", "wmae_combinado", "wmae_modelo", "mejor_ingenuo", "mejora_vs_mejor_ingenuo")}
                           for c in r["cortes"]]}
    if tipo.startswith("resultados:"):
        archivo = tipo.split(":")[1]
        return {"fuente": f"modelos/resultados/{archivo}.json", "nota": "metricas reportadas en el notebook del modelo"}
    if tipo == "recomendador":
        r = json.load(open(os.path.join(RESULTADOS, "h6_recomendador.json"), encoding="utf-8"))
        return {"fuente": "modelos/resultados/h6_recomendador.json",
                "prueba": {"accion_correcta_3min": r["prueba_3min_correcto"]},
                "no_visto": {"accion_correcta_3min": round(r["no_visto_3min_correcto"], 4)},
                "escenarios_nuevos_con_logs": r["escenarios_nuevos_logs"]}

    carpeta = "modelado_temporal" if tipo == "clasificador_temporal" else "modelado"
    salida = {}
    for conj in ["prueba", "no_visto"]:
        df = pd.read_parquet(os.path.join(LAGO, "oro", carpeta, f"{conj}.parquet")).sort_values(["id_simulacion", "minuto"]).reset_index(drop=True)
        X = df[art["variables"]]
        if art.get("escalado"):
            import joblib
            X = joblib.load(os.path.join(ARTEFACTOS, "escalador.joblib")).transform(X)
        if tipo == "anomalia":
            score = -art["modelo"].score_samples(X)
        else:
            score = art["modelo"].predict_proba(X)[:, 1]
        seguidas = SEGUIDAS_ANOMALIA if tipo == "anomalia" else 1
        alerta = alertas(df, score >= art["umbral"], seguidas)
        objetivo = art.get("objetivo", "incidente_actual")
        m = metricas_evento(df, alerta)
        # La anticipacion se entreno solo con minutos sin incidente: su PR-AUC se mide en esos minutos
        sel = (df["incidente_actual"] == 0).to_numpy() if objetivo == "incidente_5min" else np.ones(len(df), bool)
        m["pr_auc_minuto"] = float(average_precision_score(df.loc[sel, objetivo].astype(int), score[sel]))
        m["objetivo"] = objetivo + (" (minutos sin incidente)" if objetivo == "incidente_5min" else "")
        salida[conj] = _r(m)
    salida["umbral"] = round(float(art["umbral"]), 6)
    salida["minutos_seguidos"] = seguidas
    return salida


# ----------------------------------------------------------------------------- registro
def leer():
    if os.path.exists(REGISTRO):
        with open(REGISTRO, encoding="utf-8") as fh:
            return json.load(fh)
    return {"descripcion": "Registro de modelos del gemelo digital (Hito 7.3)", "modelos": {}}


def guardar(reg):
    os.makedirs(os.path.dirname(REGISTRO), exist_ok=True)
    reg["actualizado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(REGISTRO, "w", encoding="utf-8") as fh:
        json.dump(reg, fh, ensure_ascii=False, indent=2)


def _siguiente(version):
    may, men, _ = (int(x) for x in version.split("."))
    return f"{may}.{men + 1}.0"


def registrar(nota=""):
    import joblib
    reg, env = leer(), entorno()
    cambios = []
    for nombre, info in CATALOGO.items():
        ruta = os.path.join(ARTEFACTOS, f"{nombre}.joblib")
        if not os.path.exists(ruta):
            print(f"  (falta) {nombre}")
            continue
        huella = sha256(ruta)
        ent = reg["modelos"].setdefault(nombre, {"versiones": [], "produccion": None})
        if ent["versiones"] and ent["versiones"][-1]["sha256"] == huella:
            continue                                     # mismo archivo: nada nuevo que registrar
        art = joblib.load(ruta)
        version = _siguiente(ent["versiones"][-1]["version"]) if ent["versiones"] else "1.0.0"
        modelo = art.get("modelo", art.get("kmeans", art.get("recomendador", art))) if isinstance(art, dict) else art
        v = {"version": version, "sha256": huella, "bytes": os.path.getsize(ruta),
             "registrado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "algoritmo": type(modelo).__name__, "tarea": info["tarea"], "hito": info["hito"],
             "notebook": info["notebook"],
             "descripcion": art.get("descripcion", "") if isinstance(art, dict) else "",
             "variables": len(art["variables"]) if isinstance(art, dict) and "variables" in art else None,
             "huella_datos": huella_datos(info["datos"]), "entorno": env,
             "metricas": metricas(nombre, art, info["evaluar"]), "nota": nota}
        ent["versiones"].append(v)
        ent["estado"] = info["estado"]
        if info["estado"] in ("produccion", "componente"):
            ent["produccion"] = version                 # la version nueva entra a produccion
        cambios.append(f"{nombre} {version}")
    guardar(reg)
    print("Registradas:", ", ".join(cambios) if cambios else "ninguna (todo igual que antes)")
    return reg


def verificar(carpeta=ARTEFACTOS, reg=None, solo=None):
    """Devuelve lista de problemas: artefactos de produccion/componente cuya huella no coincide."""
    reg = reg or leer()
    problemas = []
    for nombre, ent in reg["modelos"].items():
        if solo and nombre not in solo:
            continue
        if ent.get("estado") not in ("produccion", "componente") or not ent.get("produccion"):
            continue
        v = next(x for x in ent["versiones"] if x["version"] == ent["produccion"])
        ruta = os.path.join(carpeta, f"{nombre}.joblib")
        if not os.path.exists(ruta):
            problemas.append(f"{nombre}: falta el archivo")
        elif sha256(ruta) != v["sha256"]:
            problemas.append(f"{nombre}: la huella no coincide con la version {v['version']} registrada")
    return problemas


def promover(nombre, version):
    reg = leer()
    ent = reg["modelos"][nombre]
    if not any(v["version"] == version for v in ent["versiones"]):
        raise SystemExit(f"{nombre} no tiene la version {version}")
    ent["produccion"] = version
    guardar(reg)
    print(f"{nombre}: version en produccion = {version}")


def recalcular(nombre):
    """Recalcula las metricas de la version en produccion (si el archivo coincide con su huella)."""
    import joblib
    reg = leer()
    ent = reg["modelos"][nombre]
    v = next(x for x in ent["versiones"] if x["version"] == ent["produccion"])
    ruta = os.path.join(ARTEFACTOS, f"{nombre}.joblib")
    if sha256(ruta) != v["sha256"]:
        raise SystemExit("El archivo no coincide con la version en produccion; use 'registrar'")
    v["metricas"] = metricas(nombre, joblib.load(ruta), CATALOGO[nombre]["evaluar"])
    v["metricas_recalculadas"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    guardar(reg)
    print(f"{nombre} {v['version']}: metricas recalculadas")


def retirar(nombre, version, motivo):
    """Marca una version como retirada (no se borra: queda en el historial con su motivo)."""
    reg = leer()
    ent = reg["modelos"][nombre]
    v = next((x for x in ent["versiones"] if x["version"] == version), None)
    if v is None:
        raise SystemExit(f"{nombre} no tiene la version {version}")
    if ent.get("produccion") == version:
        raise SystemExit("No se puede retirar la version en produccion: primero promueva otra")
    v["retirada"] = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "motivo": motivo}
    guardar(reg)
    print(f"{nombre} {version}: retirada")


def listar():
    reg = leer()
    print(f"{'modelo':<28}{'estado':<13}{'prod.':<8}{'versiones':<10}sha256")
    for n, e in reg["modelos"].items():
        v = next((x for x in e["versiones"] if x["version"] == e.get("produccion")), e["versiones"][-1])
        print(f"{n:<28}{e.get('estado', ''):<13}{str(e.get('produccion')):<8}{len(e['versiones']):<10}{v['sha256'][:16]}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    r = s.add_parser("registrar"); r.add_argument("--nota", default="")
    s.add_parser("verificar"); s.add_parser("listar")
    pr = s.add_parser("promover"); pr.add_argument("modelo"); pr.add_argument("version")
    rc = s.add_parser("recalcular"); rc.add_argument("modelo")
    rt = s.add_parser("retirar"); rt.add_argument("modelo"); rt.add_argument("version"); rt.add_argument("--motivo", required=True)
    a = p.parse_args()
    if a.cmd == "registrar":
        registrar(a.nota)
    elif a.cmd == "verificar":
        prob = verificar()
        print("OK: todos los modelos en produccion coinciden con el registro" if not prob else "\n".join(prob))
        sys.exit(1 if prob else 0)
    elif a.cmd == "promover":
        promover(a.modelo, a.version)
    elif a.cmd == "recalcular":
        recalcular(a.modelo)
    elif a.cmd == "retirar":
        retirar(a.modelo, a.version, a.motivo)
    else:
        listar()


if __name__ == "__main__":
    main()
