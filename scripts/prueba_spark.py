"""Hito 6, paso 6.1: prueba de que PySpark funciona en este equipo.

Arranca Spark en modo local (usa todos los nucleos del portatil como si fueran un cluster pequeno),
lee la tabla oro de telemetria en Parquet y hace una agregacion sencilla.

Uso (desde la raiz del proyecto, con el entorno virtual activo):
    python -m scripts.prueba_spark
"""
import os
import sys
import time

# Spark necesita saber que Python usar para sus procesos de trabajo: el del entorno virtual
os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)

from pyspark.sql import SparkSession, functions as F  # noqa: E402


def main():
    print(f"Python: {sys.version.split()[0]} | JAVA_HOME: {os.environ.get('JAVA_HOME', '(no definido)')}")
    t0 = time.time()
    spark = (SparkSession.builder.appName("gemelo-digital-prueba").master("local[*]")
             .config("spark.driver.memory", "2g").config("spark.sql.shuffle.partitions", "8")
             .config("spark.ui.showConsoleProgress", "false").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    print(f"Spark {spark.version} iniciado en {time.time() - t0:.1f} s con {spark.sparkContext.defaultParallelism} núcleos")

    ruta = os.path.join("datos", "lake", "oro", "telemetria_minuto.parquet")
    t0 = time.time()
    df = spark.read.parquet(ruta)
    print(f"Filas leídas: {df.count():,} | columnas: {len(df.columns)} | {time.time() - t0:.1f} s")

    t0 = time.time()
    (df.groupBy("grupo")
       .agg(F.countDistinct("id_simulacion").alias("escenarios"),
            F.count("*").alias("minutos"),
            F.round(100 * F.avg("incidente_actual"), 2).alias("pct_incidente"),
            F.round(F.expr("percentile_approx(latencia_p95, 0.95)"), 1).alias("p95_de_p95_ms"))
       .orderBy("grupo").show())
    print(f"Agregación en {time.time() - t0:.1f} s")
    spark.stop()
    print("PySpark funciona correctamente.")


if __name__ == "__main__":
    main()
