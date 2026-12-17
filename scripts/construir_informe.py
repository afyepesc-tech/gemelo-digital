"""Construye el informe final del proyecto (Hito 8) en Word, con diseno sobrio.

Uso (desde la raiz del proyecto):
    python -m scripts.construir_informe
Salida: docs/Informe_final_mi_tienda_inteligente.docx

Todavia no tenemos la plantilla de la Universidad San Mateo; cuando llegue, el contenido se pasa a
ella. Las cifras salen de los documentos de cada hito (docs/00 a docs/09) y de modelos/resultados/.
"""
import os

from scripts.docx_simple import Documento

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EV = os.path.join(RAIZ, "docs", "evidencias")
SALIDA = os.path.join(RAIZ, "docs", "Informe_final_mi_tienda_inteligente.docx")
TITULO = "Mi Tienda Inteligente"
SUBTITULO = "Minería de datos para pronóstico y alertas en pequeños negocios"
AUTORES = "Andres Felipe Yepes Castillo y Yurley Molina González"


def ev(nombre):
    return os.path.join(EV, nombre)


def portada(d):
    d.parrafo("UNIVERSIDAD SAN MATEO", alineacion="center", antes=600, despues=60, tam=28, negrita=True, color="1F3864")
    d.parrafo("Minería de datos", alineacion="center", despues=40, tam=24)
    d.parrafo("Con apoyo de Modelado y Simulación, y SRE + Observabilidad", alineacion="center", despues=1400, tam=20, color="595959")
    d.parrafo(TITULO, alineacion="center", despues=120, tam=52, negrita=True, color="1F3864")
    d.parrafo(SUBTITULO, alineacion="center", despues=240, tam=30, color="1F3864")
    d.parrafo("Informe final del proyecto integrador", alineacion="center", despues=1500, tam=26, color="404040")
    d.parrafo("Presentado por", alineacion="center", despues=40, tam=22, color="595959")
    d.parrafo("Andres Felipe Yepes Castillo", alineacion="center", despues=20, tam=24, negrita=True)
    d.parrafo("Yurley Molina González", alineacion="center", despues=600, tam=24, negrita=True)
    d.parrafo("Docente: [nombre del docente]", alineacion="center", despues=1200, tam=22, color="595959")
    d.parrafo("Diciembre de 2026", alineacion="center", tam=22)


def resumen(d):
    d.salto_pagina()
    d.parrafo("Resumen", "Ttulo1")
    d.p("Un pequeño negocio necesita saber dos cosas: que su operación no se cae y cuánto va a vender. **Mi Tienda Inteligente** "
        "aplica minería de datos a las dos. La primera parte, el **Monitoreo**, es un gemelo digital de una plataforma de pagos: "
        "un modelo de colas en SimPy que generó 120 días de telemetría por minuto con 289 fallas inyectadas. Con esos datos "
        "comparamos modelos contra la alerta tradicional por umbral fijo (latencia p95 > 800 ms o error > 2 % durante 2 minutos). "
        "La segunda parte, **Ventas**, usa datos reales de 45 tiendas (Kaggle) para pronosticar la venta de la semana siguiente con "
        "**modelos supervisados**, XGBoost y un **árbol de decisión**, y lleva lo aprendido a una tienda de barrio con el "
        "calendario colombiano y una proyección a 3 y 6 meses.")
    d.p("En el Monitoreo, con 21 días de prueba y 49 fallas, XGBoost detectó el 100 % de las fallas con 0,24 falsas alarmas por "
        "día, frente al 85,7 % y 1,76 del umbral fijo. Con variables temporales las falsas alarmas bajaron a 0,05 por día, y un "
        "modelo de anticipación avisó antes el 82,9 % de las fallas con precursor. Un detector LOF entrenado solo con tráfico "
        "normal encontró el 100 % de una falla nunca vista, y el clustering agrupó los incidentes por causa. Las tres hipótesis "
        "se confirmaron.")
    d.p("En Ventas, el pronóstico de la semana siguiente le gana a la mejor regla ingenua por 19,6 % (WMAE). Un solo árbol de "
        "decisión queda en medio: con la misma regla de temporada alta es 7,9 % mejor que la regla, pero peor que XGBoost; su "
        "versión de profundidad 3 se puede leer y muestra que casi todo depende del promedio de las últimas 4 semanas. Para la "
        "tienda pequeña, el pronóstico de corto plazo se equivoca 30 % menos que repetir la semana pasada en las tiendas "
        "pequeñas reales (34 % en una tienda de barrio simulada), y la proyección de 3 meses cae dentro de su rango en el 96 % "
        "de las tiendas reales. Todo queda en un portal web seguro, con registro de modelos, "
        "deriva, análisis de sesgos y pruebas automáticas.")
    d.p("**Palabras clave:** minería de datos, aprendizaje supervisado, árbol de decisión, pronóstico de ventas, pequeños negocios, "
        "detección de incidentes, gemelo digital, MLOps.")
    d.parrafo("Abstract", "Ttulo2")
    d.p("Mi Tienda Inteligente applies data mining to two needs of a small business. The Monitoring module is a digital twin of "
        "a payment platform (a SimPy queueing model with 289 injected failures): on 21 held-out days, XGBoost detected 100 % of "
        "failures with 0.24 false alarms per day, against 85.7 % and 1.76 for a fixed-threshold alert, and an anticipation model "
        "warned about 82.9 % of failures with precursors. The Sales module uses real weekly sales of 45 stores to forecast the "
        "next week with supervised models: XGBoost beats the best naive rule by 19.6 % (WMAE), while a single decision tree is "
        "7.9 % better than the rule but worse than XGBoost, and its depth-3 version gives readable rules. For small shops, the "
        "short-term forecast is 30 % more accurate than repeating last week on real small stores (34 % on a simulated corner "
        "shop), and the 3-month projection falls within its range in 96 % of the real stores.")
    d.p("**Keywords:** data mining, supervised learning, decision tree, sales forecasting, small business, incident detection, MLOps.")


def contenido(d):
    d.salto_pagina()
    # Mismo aspecto que un título 1, pero sin nivel de esquema: así no aparece dentro de su propio índice
    d.parrafo("Contenido", antes=240, despues=160, tam=32, negrita=True, color="1F3864")
    d.tabla_contenido()


def introduccion(d):
    d.titulo1("1. Introducción")
    d.p("Este informe recoge el proyecto integrador de la materia Minería de datos, que desarrollamos durante el semestre con "
        "el apoyo de Modelado y Simulación, y SRE + Observabilidad. La idea surgió de una pregunta práctica: los equipos que "
        "operan plataformas digitales se enteran de los problemas por alertas muy simples, del tipo “avisar si la latencia pasa "
        "de 800 ms”. ¿Puede la minería de datos hacerlo mejor?")
    d.p("Para responderla necesitábamos datos de una plataforma real con sus fallas etiquetadas, y no los teníamos. Por eso "
        "construimos un **gemelo digital**: un simulador que se comporta como una plataforma de pagos y genera la misma "
        "telemetría que ella. Como nosotros decidimos cuándo ocurre cada falla, sabemos exactamente qué minutos fueron "
        "incidente y podemos medir con precisión qué tan bien detecta cada método.")
    d.p("Cuando terminamos los ocho hitos del Monitoreo quisimos llevar la minería de datos a un problema más cercano: el de un "
        "**pequeño negocio** que quiere saber cuánto va a vender. Por eso el proyecto se amplió con un módulo de **Ventas** sobre "
        "datos reales de 45 tiendas, donde usamos **aprendizaje supervisado** (XGBoost y un árbol de decisión), y con un módulo "
        "**Mi negocio**, donde cualquier tienda puede ver su pronóstico y su proyección. De ahí el nombre: Mi Tienda Inteligente.")
    d.p("El centro del trabajo es la **minería de datos**. Seguimos la metodología CRISP-DM y aplicamos las tareas que vimos en "
        "la materia sobre los mismos datos: **clasificación** (¿este minuto es un incidente?), **regresión** (¿cuánto se va a "
        "vender?), **detección de anomalías**, **agrupamiento**, **reglas de asociación**, **series de tiempo** y **minería de "
        "textos** sobre los logs. La simulación, la API y el portal son el apoyo: sirven para tener datos con etiquetas "
        "confiables y para que los modelos se puedan usar.")
    d.p("Cada paso tuvo su documento, sus evidencias y su commit en el repositorio. Este informe los reúne: primero el problema y "
        "la metodología, luego los datos y los resultados del Monitoreo, después el módulo de Ventas, el despliegue y, al final, "
        "la discusión de lo que funcionó y lo que no. El código completo está en el repositorio del proyecto: "
        "https://github.com/afyepesc-tech/gemelo-digital.")


def problema(d):
    d.titulo1("2. Planteamiento del problema")
    d.titulo2("2.1 Contexto")
    d.p("Trabajamos sobre una plataforma de pagos en línea. Cada pago pasa por una API, por el servicio de pagos y por la "
        "base de datos, y se consulta a una pasarela externa (el banco) para autorizar la transacción. Si alguna de esas piezas "
        "falla o se pone lenta, el cliente no puede pagar.")
    d.p("La alerta tradicional por umbral fijo tiene dos problemas. Primero, **avisa tarde**: solo se dispara cuando el daño "
        "ya es visible para el cliente. Segundo, **se confunde con los picos normales**: en los días de quincena la demanda "
        "casi se duplica, la latencia sube sin que haya una falla y aparecen falsas alarmas que cansan al equipo. Con el tiempo, "
        "el equipo empieza a ignorarlas (fatiga de alertas).")
    d.p("En las ventas pasa algo parecido. Un tendero planea sus pedidos con reglas sencillas (“lo mismo que la semana pasada” o "
        "“lo mismo que el año pasado”), que fallan justo en las fechas que más importan: la quincena, la prima, los festivos y "
        "diciembre.")
    d.titulo2("2.2 Preguntas de investigación")
    d.p("**Pregunta principal (Monitoreo).** ¿Un modelo de minería de datos detecta y anticipa los incidentes de la plataforma "
        "mejor que la alerta por umbral fijo (latencia p95 > 800 ms o tasa de error > 2 % durante 2 minutos), medido en recall de "
        "incidentes, falsas alarmas por día y tiempo medio de detección (MTTD)?")
    d.p("**Pregunta del módulo Ventas.** Con datos históricos de ventas, ¿un modelo **supervisado** (XGBoost o un árbol de decisión) "
        "pronostica la venta de la semana siguiente mejor que las reglas que usaría un negocio sin modelo, y se puede llevar ese "
        "pronóstico a una tienda pequeña colombiana?")
    d.titulo2("2.3 Hipótesis")
    d.tabla(["Hipótesis", "Enunciado", "Cómo se prueba"],
            [["H1", "Las variables temporales (rezagos, tendencias, medias móviles) permiten anticipar el incidente.",
              "Modelo de anticipación a 5 minutos frente al modelo de detección (hito 5)"],
             ["H2", "Un detector entrenado solo con tráfico normal encuentra fallas nunca vistas.",
              "Isolation Forest y LOF con una falla reservada y con datos reales del NAB (hito 4)"],
             ["H3", "Los incidentes se agrupan solos según su causa.",
              "K-means y clustering jerárquico sobre los síntomas, sin usar el tipo de falla (hito 4)"]],
            anchos=[1.2, 4.5, 4.3], titulo="Hipótesis del proyecto.")
    d.titulo2("2.4 Objetivos")
    d.p("**Objetivo general.** Aplicar minería de datos a dos necesidades de un pequeño negocio: detectar y anticipar incidentes en "
        "una plataforma de pagos (comparando con la alerta por umbral fijo) y pronosticar sus ventas (comparando con las reglas "
        "ingenuas), y dejar los mejores modelos desplegados de forma segura y gobernada.")
    d.p("**Objetivos específicos:**")
    d.lista(["Construir un gemelo digital de la plataforma que genere telemetría por minuto con fallas etiquetadas.",
             "Organizar los datos en una arquitectura lakehouse con un pipeline ELT y controles de calidad.",
             "Entrenar y comparar modelos supervisados, no supervisados, temporales y de texto con métricas por evento.",
             "Probar las hipótesis H1, H2 y H3.",
             "Evaluar si el procesamiento escala con PySpark y construir un recomendador de acciones para el operador.",
             "Desplegar los modelos en una API segura con tablero, registro de modelos, monitoreo de deriva y análisis de sesgos.",
             "Comparar modelos supervisados (XGBoost y árbol de decisión) para pronosticar la venta semanal de 45 tiendas reales.",
             "Llevar el pronóstico y una proyección a 3 y 6 meses a una tienda pequeña, con el calendario colombiano."],
            numerada=True)


def marco(d):
    d.titulo1("3. Marco de referencia")
    d.titulo2("3.1 Gemelo digital")
    d.p("Un gemelo digital es una representación de un sistema físico o lógico que se comporta como él y permite estudiarlo "
        "sin tocar el sistema real (Grieves y Vickers, 2017). En nuestro caso es un **modelo de eventos discretos**: cada "
        "solicitud llega, espera en colas, usa recursos (workers, conexiones a la base de datos) y sale con un tiempo de "
        "respuesta y un código de resultado.")
    d.titulo2("3.2 Conceptos de SRE")
    d.p("La ingeniería de confiabilidad de sitios (SRE) mide la salud de un servicio con **SLI** (indicadores, como la "
        "disponibilidad o la latencia p95) y **SLO** (los objetivos para esos indicadores). Lo que el SLO permite fallar es el "
        "**presupuesto de error**. El **MTTD** es el tiempo entre el inicio de una falla y la primera alerta (Beyer et al., 2016). "
        "Un **runbook** es la guía de acciones ante cada tipo de incidente, y un **postmortem** es el análisis posterior, sin "
        "culpables, de lo que pasó.")
    d.titulo2("3.3 Técnicas de minería de datos utilizadas")
    d.tabla(["Familia", "Técnicas", "Para qué se usó"],
            [["Supervisado", "Regresión logística L1/L2, Lasso/Ridge, árbol de decisión, Random Forest, XGBoost (Chen y Guestrin, 2016)",
              "Detectar el incidente y anticiparlo"],
             ["Anomalías", "Isolation Forest (Liu et al., 2008), LOF (Breunig et al., 2000)", "Detectar fallas sin etiquetas (H2)"],
             ["No supervisado", "PCA, K-means, jerárquico (Ward), silueta (Rousseeuw, 1987)", "Agrupar incidentes por causa (H3)"],
             ["Asociación", "Apriori (Agrawal y Srikant, 1994)", "Reglas de diagnóstico para el runbook"],
             ["Series de tiempo", "Descomposición, Holt-Winters, ARIMA (Hyndman y Athanasopoulos, 2021)", "Pronóstico de demanda y alertas por desviación"],
             ["Texto", "Plantillas de log (idea de Drain), TF-IDF, Naive Bayes, regresión logística", "Diagnosticar el tipo de falla por los logs"],
             ["Recomendación", "k vecinos más cercanos con voto de varias fuentes", "Sugerir la acción del runbook"],
             ["Big Data", "Apache Spark (PySpark) en modo local", "Prueba de escalabilidad"],
             ["Supervisado (Ventas)", "XGBoost con error absoluto y árbol de decisión de regresión (Breiman et al., 1984)",
              "Pronosticar la venta de la semana siguiente y explicarla con reglas"],
             ["Ventas: patrones", "Regla doble con escala robusta, k-means, ABC-XYZ", "Semanas anormales, segmentos de tiendas y departamentos"],
             ["Pequeños negocios", "Selección de método por validación, calendario colombiano, regresión ridge sobre log(venta)",
              "Pronóstico de 14 días y proyección a 3 y 6 meses"]],
            anchos=[2, 5, 3.4], titulo="Técnicas de minería de datos aplicadas en el proyecto.")
    d.titulo2("3.4 Aprendizaje supervisado y no supervisado")
    d.p("En el **aprendizaje supervisado** el modelo aprende de ejemplos en los que ya se conoce la respuesta. En el Monitoreo la "
        "respuesta es si cada minuto estaba en incidente (lo sabemos porque nosotros inyectamos las fallas); en Ventas es la venta "
        "real de cada semana, que viene en los datos históricos. Con esos ejemplos el modelo aprende la relación entre las "
        "variables de entrada y la respuesta, y después se mide con datos que no vio.")
    d.p("Un **árbol de decisión** hace preguntas sobre las variables, una a la vez (“¿el promedio de las últimas 4 semanas es "
        "mayor que US$ 33.387?”), hasta llegar a una hoja con la respuesta. Para regresión, la respuesta de cada hoja es el "
        "promedio de los ejemplos que caen en ella. Su gran ventaja es que se puede leer como reglas; su desventaja es que un "
        "solo árbol se sobreajusta con facilidad y es inestable. **Random Forest** promedia muchos árboles hechos con muestras "
        "distintas, y **XGBoost** construye cientos de árboles pequeños en los que cada uno corrige el error de los anteriores "
        "(Chen y Guestrin, 2016). Por eso en el proyecto usamos el árbol para entender y comparar, y XGBoost para pronosticar.")
    d.p("En el **aprendizaje no supervisado** no hay respuesta conocida: el modelo busca estructura en los datos por sí solo. "
        "Lo usamos para tres cosas. La primera es la **detección de anomalías**: Isolation Forest y LOF aprenden cómo es el "
        "tráfico normal y marcan lo que se aleja de él, sin haber visto nunca una falla; LOF compara la densidad de cada punto "
        "con la de sus vecinos (Breunig et al., 2000). Esa es la prueba de H2, porque en la realidad casi nunca hay fallas "
        "etiquetadas. La segunda es el **agrupamiento**: PCA resume las variables en pocos ejes y K-means y el método jerárquico "
        "forman grupos de incidentes parecidos; la silueta indica cuántos grupos tiene sentido formar (Rousseeuw, 1987). Si los "
        "grupos coinciden con la causa de la falla sin que el modelo la conozca, se confirma H3. La tercera son las **reglas de "
        "asociación** (Apriori), que encuentran síntomas que suelen aparecer juntos.")
    d.p("En Ventas también aparecen las dos familias: el pronóstico es supervisado, y las semanas anormales y los segmentos de "
        "tiendas son no supervisados.")
    d.titulo2("3.5 Metodologías CRISP-DM y TDSP")
    d.p("CRISP-DM (Chapman et al., 2000) organiza un proyecto de minería de datos en seis fases: comprensión del negocio, "
        "comprensión de los datos, preparación, modelado, evaluación y despliegue. El TDSP de Microsoft agrega prácticas para "
        "trabajar en equipo y desplegar: estructura estándar del repositorio, control de versiones, roles y aceptación del "
        "modelo. Usamos CRISP-DM como metodología principal y tomamos del TDSP lo que le faltaba.")
    d.p("La tabla muestra cómo aplicamos cada fase de CRISP-DM en el proyecto y en qué parte de este informe está:")
    d.tabla(["Fase de CRISP-DM", "Qué hicimos en el proyecto", "Dónde está"],
            [["1. Comprensión del negocio", "Pregunta, hipótesis, SLI/SLO y criterio de éxito frente al umbral fijo; en Ventas, "
              "qué necesita saber un tendero", "Capítulo 2"],
             ["2. Comprensión de los datos", "Simulador, NAB real y ventas de 45 tiendas; análisis exploratorio, desbalance, "
              "firmas de falla y estacionalidad", "Capítulos 5 y 7.1"],
             ["3. Preparación de los datos", "Lakehouse bronce, plata y oro; limpieza de duplicados y vacíos; 47 variables "
              "temporales; partición por escenarios", "Capítulos 4.3 y 5.3"],
             ["4. Modelado", "Clasificación, regresión, anomalías, agrupamiento, asociación, series de tiempo y textos",
              "Capítulos 6 y 7"],
             ["5. Evaluación", "Métricas por evento (fallas detectadas, MTTD, falsas alarmas) y WMAE en cortes que el modelo no vio",
              "Capítulos 4.4, 6, 7 y 9"],
             ["6. Despliegue", "API segura, portal, registro de modelos, deriva y sesgos", "Capítulo 8"]],
            anchos=[2.6, 5.6, 2.2], titulo="Fases de CRISP-DM en el proyecto.")
    d.p("El trabajo no fue lineal: al evaluar volvimos varias veces a fases anteriores. Por ejemplo, al ver que XGBoost perdía en "
        "Navidad regresamos a la preparación para probar variables nuevas, y el árbol de decisión de Ventas se agregó después, "
        "como otra vuelta del ciclo de modelado y evaluación.")


def metodologia(d):
    d.titulo1("4. Metodología")
    d.titulo2("4.1 Plan en ocho hitos y etapa de Ventas")
    d.tabla(["Hito", "Tema del curso", "Fase CRISP-DM", "Peso"],
            [["1", "Equipos, entorno y dataset (simulador)", "Negocio y datos", "15 %"],
             ["2", "Lakehouse, ELT, calidad del dato y EDA", "Datos y preparación", "12 %"],
             ["3", "Regresión regularizada, árboles, Random Forest, XGBoost", "Modelado y evaluación", "15 %"],
             ["4", "Anomalías, PCA, clustering, reglas de asociación", "Modelado y evaluación", "13 %"],
             ["5", "Variables temporales, series de tiempo, NLP", "Modelado y evaluación", "13 %"],
             ["6", "Escalabilidad con PySpark y sistema de recomendación", "Modelado y despliegue", "10 %"],
             ["7", "API con FastAPI, tablero, MLOps, ética y gobernanza", "Despliegue", "15 %"],
             ["8", "Informe final y sustentación", "Cierre", "7 %"]],
            anchos=[0.8, 5, 2.6, 1], titulo="Plan del proyecto por hitos (Monitoreo).")
    d.p("Después de los ocho hitos, el proyecto siguió con una etapa propia de Ventas, con el mismo método de trabajo:")
    d.tabla(["Paso", "Contenido", "Peso en la etapa"],
            [["V1", "Datos de 45 tiendas, ELT, formato mínimo de ventas y portal", "15 %"],
             ["V2 y V2b", "Pronóstico supervisado de la semana siguiente: XGBoost y árbol de decisión", "20 % y 5 %"],
             ["V3", "Semanas anormales, segmentación de tiendas y ABC-XYZ de departamentos", "20 %"],
             ["V4 y V4b", "Mi negocio: archivo propio, calendario colombiano y proyección a 3 y 6 meses", "20 % y 10 %"],
             ["V5", "Ficha del modelo, subgrupos, deriva, licencia y documentos", "10 %"]],
            anchos=[1.4, 6.6, 2], titulo="Pasos de la etapa de Ventas.")
    d.titulo2("4.2 Entorno de trabajo")
    d.p("Todo se hizo en un portátil con un procesador i5-1035G1 de 8 hilos y 20 GB de RAM, con Windows 11. Usamos Python 3.13 "
        "en un entorno virtual, MongoDB 9.0 como base de datos de origen, PySpark 4.3 con Java 17, VS Code con Jupyter y Git con "
        "un repositorio privado en GitHub. Los notebooks se ejecutan desde la terminal con `nbconvert` para que las salidas "
        "queden guardadas. Todas las semillas son fijas (2026 para el simulador y 42 para la partición), así que los resultados "
        "se pueden reproducir.")
    d.titulo2("4.3 Partición de los datos")
    d.p("Los minutos de un mismo día están relacionados entre sí, así que partir por filas dejaría pasar información de la "
        "prueba al entrenamiento. Por eso la partición se hizo por **escenarios completos**, estratificada por grupo y tipo de día.")
    d.tabla(["Conjunto", "Escenarios", "Minutos", "Uso"],
            [["Entrenamiento", "65", "93.600", "Ajustar los modelos"],
             ["Validación", "22", "31.680", "Elegir hiperparámetros y umbrales"],
             ["Prueba", "21 (5 de quincena)", "30.240", "Evaluación final, usada una sola vez (49 fallas)"],
             ["No vistos", "12", "17.280", "Generalización a una falla nueva (lentitud de la pasarela)"]],
            anchos=[2, 2.2, 1.6, 4.6], titulo="Partición por escenarios (semilla 42).")
    d.titulo2("4.4 Métricas de evaluación")
    d.p("Con el 96 % de los minutos sin incidente, un modelo que nunca avise tendría 96 % de exactitud. Por eso no usamos la "
        "exactitud. Medimos en dos niveles:")
    d.lista(["**Por minuto:** precisión, recall, F1 y PR-AUC.",
             "**Por evento (visión SRE):** porcentaje de fallas detectadas (recall de incidentes), MTTD y falsas alarmas por día. "
             "Una alerta en los 5 minutos previos a una falla cuenta como anticipación, no como falsa alarma, y el MTTD puede ser "
             "negativo si el sistema avisa antes del inicio."])
    d.p("La línea base es la alerta por umbral fijo definida en la comprensión del negocio. Los criterios de éxito fijados al "
        "inicio fueron: recall de incidentes ≥ 85 %, precisión ≥ 70 %, ≤ 2 falsas alarmas por día y MTTD menor que el del umbral.")


def datos(d):
    d.titulo1("5. Datos del Monitoreo")
    d.titulo2("5.1 El gemelo digital")
    d.p("El simulador es un modelo de colas en SimPy. Las solicitudes llegan según un proceso de Poisson cuya tasa cambia con "
        "la hora del día y es 1,8 veces mayor en quincena. Cada solicitud espera un worker de la API (hay 2), pide una conexión "
        "a la base de datos (pool de 3) y, si es un pago o un reembolso, consulta al banco. Los tiempos de servicio siguen una "
        "distribución lognormal. Se inyectan cuatro tipos de falla:")
    d.tabla(["Tipo", "Qué simula", "Cómo se implementa"],
            [["Latencia", "Base de datos lenta", "El tiempo de consulta se multiplica entre 6 y 14 veces"],
             ["Errores", "Pasarela del banco con fallas", "Entre 5 % y 25 % de las llamadas al banco fallan (502)"],
             ["Saturación", "Fuga de conexiones", "Un proceso toma 2 o 3 conexiones del pool y no las devuelve"],
             ["Lentitud de la pasarela", "Banco muy lento (reservada, no se usa para entrenar)",
              "El tiempo del banco se multiplica entre 4 y 10 veces y aparecen timeouts (504)"]],
            anchos=[2, 3.2, 5], titulo="Tipos de falla del simulador.")
    d.p("El 70 % de las fallas se programaron con un **precursor**: entre 3 y 10 minutos de degradación leve antes del incidente. "
        "El resto son abruptas, como pasa en la realidad. Se generaron 120 escenarios de un día: 96 estándar, 12 normales (sin "
        "fallas) y 12 con la falla no vista. En total son 172.800 minutos y 289 fallas. Hay un incidente activo en el 3,89 % de "
        "los minutos, y solo el 0,84 % de los minutos está en los 5 minutos previos a uno. La validación del simulador mostró "
        "una disponibilidad de 99,84 % en los escenarios sin fallas y una demanda 1,76 veces mayor en quincena.")
    d.figura(ev("F2_05_firmas_fallas.png"),
             "Figura F2.5 – Comparativa de métricas de latencia, tasa de error, uso del pool de base de datos y longitud de cola "
             "de la API en distintos escenarios de operación (diagrama de cajas) (Hito 1).", 15.5)
    d.p("La figura muestra que cada falla deja una firma distinta. Los errores del banco casi no mueven la latencia, y la "
        "saturación se nota sobre todo en el pool de conexiones. Esta segunda observación es la que explica, más adelante, por qué "
        "el umbral fijo pierde la mitad de las saturaciones.")
    d.titulo2("5.2 Dataset real: Numenta Anomaly Benchmark")
    d.p("Para comprobar que los métodos no solo aprenden las reglas del simulador, usamos el NAB (Lavin y Ahmad, 2015): 24 series "
        "reales de servicios en la nube, con 137.301 puntos cada 5 minutos y 49 ventanas de anomalía etiquetadas. A diferencia "
        "de los datos simulados, el NAB sí necesitó limpieza: 45 marcas de tiempo duplicadas y 4.155 puntos faltantes, de los "
        "cuales solo se interpolaron los huecos cortos.")
    d.titulo2("5.3 Arquitectura lakehouse y pipeline ELT")
    d.p("Los datos se organizaron en una arquitectura de medallón con tres capas en Parquet: **bronce** (copia fiel de MongoDB y "
        "del NAB), **plata** (datos limpios y validados) y **oro** (tablas listas para cada uso: telemetría por minuto, una fila "
        "por incidente, KPIs de SLO por escenario y la tabla de validación del NAB). Elegimos ELT en lugar de ETL porque guarda "
        "el dato original: si cambia una regla de limpieza, basta con volver a transformar desde bronce. Cada ejecución deja un "
        "manifiesto con la huella SHA-256 de cada tabla y un reporte de calidad.")
    d.figura(ev("H2_01_arquitectura_lakehouse.png"),
             "Figura H2.1 – Arquitectura lakehouse del proyecto: fuentes, capas bronce, plata y oro, y consumidores (Hito 2).", 15)
    d.titulo2("5.4 Lo que mostró el análisis exploratorio")
    d.lista(["**Desbalance fuerte:** 25 minutos normales por cada minuto de incidente, y 119 por cada minuto previo a uno.",
             "**Atípicos que no son incidentes:** de los minutos con latencia p95 atípica, solo el 37 % son incidentes; el 56 % son "
             "minutos de quincena sin falla. Por eso los atípicos no se eliminaron: son justo la información que el modelo necesita.",
             "**Redundancia:** la tasa de error y el éxito de transacciones son casi la misma variable (Spearman −0,97), así que se dejó solo la primera.",
             "**Señales previas:** en las fallas con precursor (67 % del total) hay aviso en los 5 minutos previos, por ejemplo un "
             "uso del pool de 36 % antes de una saturación, frente a 3 % en lo normal."])


def resultados(d):
    d.titulo1("6. Resultados del Monitoreo")
    d.p("En esta sección se presentan los resultados en el conjunto de prueba (21 escenarios y 49 fallas que ningún modelo vio "
        "durante el entrenamiento) y en los 12 escenarios con la falla no vista.")

    d.titulo2("6.1 Detección supervisada: árbol de decisión, Random Forest y XGBoost (hito 3)")
    d.p("Es un problema **supervisado de clasificación**: cada minuto viene etiquetado como incidente o normal, y el modelo aprende "
        "a responder si el minuto actual está en incidente usando solo las 9 variables de ese minuto. Se probaron una regresión "
        "logística regularizada (ganó L1 con C = 0,1), un **árbol de decisión**, Random Forest y XGBoost, con pesos por clase para "
        "compensar el desbalance.")
    d.p("El árbol mostró bien el **sobreajuste**: al hacerlo más profundo, el PR-AUC de entrenamiento seguía subiendo pero el de "
        "validación se estancaba, y se controló exigiendo un mínimo de casos por hoja (profundidad 12, PR-AUC de 0,960 en "
        "validación). Su versión de profundidad 3 da reglas fáciles de explicar; por ejemplo, con más de 326 solicitudes por "
        "minuto (pico de quincena), un uso moderado del pool **no** se considera incidente. Es justo la distinción que el umbral "
        "fijo no sabe hacer.")
    d.tabla(["Modelo", "PR-AUC", "Precisión", "Fallas detectadas", "MTTD (min)", "Falsas alarmas/día"],
            [["Umbral fijo", "—", "0,910", "85,7 %", "1,48", "1,76"],
             ["Regresión logística (L1)", "0,963", "0,965", "100 %", "1,27", "1,14"],
             ["Árbol de decisión", "0,942", "0,961", "98,0 %", "0,48", "0,62"],
             ["Random Forest", "**0,966**", "0,960", "100 %", "**0,45**", "0,43"],
             ["**XGBoost (elegido)**", "0,964", "**0,975**", "100 %", "0,96", "**0,24**"]],
            anchos=[3, 1.3, 1.3, 1.8, 1.4, 1.8], titulo="Detección en el conjunto de prueba (49 fallas).")
    d.figura(ev("H3_10_resultados_prueba.png"),
             "Figura H3.10 – Curvas precisión-recall y métricas operativas de los modelos supervisados frente al umbral fijo en prueba (Hito 3).", 16)
    d.p("Todos los modelos cumplen los criterios de éxito. Elegimos **XGBoost** porque tiene la mayor precisión (cuando avisa, "
        "casi siempre es un incidente real) y 7 veces menos falsas alarmas que el umbral fijo. La mejora se explica con dos "
        "datos. El umbral fijo detecta solo el **53 % de las saturaciones**, porque estas llenan el pool sin pasar los 800 ms. Y da "
        "**5,4 falsas alarmas por día en quincena**, frente a 0 de XGBoost y Random Forest, porque la latencia sube con la demanda. "
        "Los modelos aprenden que un p95 alto con mucha demanda es normal. En los escenarios no vistos, todos los modelos "
        "detectaron el 100 % de la falla nueva, porque sus síntomas se parecen a los de fallas conocidas.")

    d.titulo2("6.2 Detección de anomalías: hipótesis H2 (hito 4)")
    d.p("Isolation Forest y LOF se entrenaron **solo con tráfico normal** (89.091 minutos), y su umbral se fijó en el percentil "
        "99,5 de los puntajes normales, sin mirar las etiquetas. La alerta exige 2 minutos seguidos sobre el umbral.")
    d.tabla(["Conjunto", "Modelo", "Fallas detectadas", "MTTD (min)", "Falsas alarmas/día"],
            [["Prueba", "Umbral fijo", "85,7 %", "1,48", "1,76"],
             ["Prueba", "Isolation Forest", "57,1 %", "2,96", "0,67"],
             ["Prueba", "**LOF**", "**98,0 %**", "**−0,04**", "0,29"],
             ["No vistos", "Umbral fijo", "88,5 %", "0,96", "1,25"],
             ["No vistos", "Isolation Forest", "65,4 %", "2,24", "0,00"],
             ["No vistos", "**LOF**", "**100 %**", "**−0,46**", "0,00"]],
            anchos=[1.6, 2.4, 2, 1.6, 2], titulo="Detectores de anomalías entrenados solo con tráfico normal.")
    d.figura(ev("H4_02_falla_no_vista.png"),
             "Figura H4.2 – Puntajes de Isolation Forest y LOF durante la falla no vista (lentitud de la pasarela) en `esc_0001` (Hito 4).", 15)
    d.p("**H2 se confirma.** LOF, sin haber visto ninguna falla, detecta el 100 % de las fallas de los escenarios no vistos, y su "
        "MTTD negativo indica que avisa antes del inicio porque nota los precursores. Con los datos reales del NAB, Isolation "
        "Forest detectó el 72,9 % de las ventanas de anomalía (35 de 48), frente al 25 % de una regla simple (z > 3). Isolation "
        "Forest fue débil en el simulador porque corta una variable a la vez, y una falla que se nota en una sola de las 9 "
        "variables queda diluida. LOF compara distancias en todas a la vez y no tiene ese problema.")

    d.titulo2("6.3 PCA y clustering de incidentes: hipótesis H3 (hito 4)")
    d.p("Con PCA, tres componentes explican el 91 % de la variación de los síntomas. La primera es la degradación general y la "
        "segunda es casi solo la demanda: la demanda es una dimensión aparte de la degradación, y por eso un pico de quincena no "
        "debe confundirse con una falla. Para el clustering, las 289 fallas se describieron con 12 variables de síntomas, sin usar "
        "el tipo ni la severidad. La silueta eligió k = 8.")
    d.figura(ev("H4_07_clusters_vs_tipo.png"),
             "Figura H4.7 – Incidentes en el plano de las dos primeras componentes: tipo real (izquierda) y grupos de K-means con k = 8 (derecha) (Hito 4).", 16)
    d.p("**H3 se confirma, con un matiz.** La homogeneidad es de 0,956: 7 de los 8 grupos tienen un solo tipo de falla. La "
        "completitud es de 0,63, porque un mismo tipo queda repartido en varios grupos según su **severidad**. El clustering "
        "descubrió “tipo × severidad”, que es más información de la que se buscaba. Además, la falla no vista formó su propio "
        "grupo (10 de 13 casos), lo cual es útil en operación: un grupo nuevo indica un problema distinto.")
    d.titulo3("Reglas de asociación")
    d.p("Con Apriori sobre síntomas discretizados encontramos reglas que explican con datos la debilidad del umbral fijo. De los "
        "minutos con p95 > 800 ms en quincena, solo el 38,7 % son incidente, y cuando la demanda es alta sin pool ni errores "
        "altos, solo el 0,2 %. También salieron reglas de diagnóstico, como {pool de la BD > 90 %} → saturación (confianza 100 %), "
        "que pasaron al runbook y al recomendador.")

    d.titulo2("6.4 Anticipación con variables temporales: hipótesis H1 (hito 5)")
    d.p("A cada minuto se le agregó información de los minutos anteriores del mismo escenario: rezagos, cambios, medias móviles "
        "de 5 y 15 minutos, pendiente y puntaje z de cada señal, más la hora en seno y coseno. Se pasó de 9 a 47 variables. Con "
        "ellas se entrenó un XGBoost para predecir si empieza una falla en los próximos 5 minutos.")
    d.tabla(["Modelo", "Fallas con precursor avisadas antes", "Minutos antes (prom.)", "Falsas alarmas/día"],
            [["Umbral fijo", "31,4 %", "2,45", "1,76"],
             ["XGBoost de detección (hito 3)", "34,3 %", "2,58", "0,24"],
             ["Anticipación sin memoria (9 variables)", "77,1 %", "3,96", "0,57"],
             ["**Anticipación temporal (47 variables)**", "**82,9 %**", "3,76", "0,52"]],
            anchos=[3.8, 2.6, 1.8, 1.8], titulo="Anticipación de fallas en prueba.")
    d.figura(ev("H5_01_anticipacion.png"),
             "Figura H5.1 – Fallas avisadas antes de empezar y falsas alarmas por día de cada enfoque en prueba (Hito 5).", 16)
    d.p("**H1 se confirma.** Se pasó de avisar antes el 34 % de las fallas con precursor al 83 %, con una mediana de 4 minutos de "
        "anticipación y menos de una falsa alarma por día. La mayor parte de la ganancia viene de entrenar para el objetivo "
        "correcto; las variables temporales suman 6 puntos y reducen las falsas alarmas en los escenarios no vistos. Las fallas "
        "abruptas no se pudieron anticipar con ningún método: es un límite real. En detección, las variables temporales subieron "
        "el PR-AUC de 0,964 a 0,989 y bajaron las falsas alarmas de 0,24 a **0,05 por día**. Combinando anticipación y detección, "
        "el MTTD queda en **−0,86 minutos**: en promedio, el sistema avisa antes de que empiece la falla.")

    d.titulo2("6.5 Series de tiempo (hito 5)")
    d.p("Con 14 días seguidos sin fallas para entrenar y 4 días con 12 fallas para probar, la estacionalidad diaria explica el "
        "93,3 % de la variación de la demanda. Holt-Winters pronosticó la demanda del día siguiente con un MAPE de 6,2 %, frente "
        "al 11,6 % del pronóstico ingenuo (“igual que ayer”). En cambio, ARIMA no aportó nada sobre el residuo de Holt-Winters, "
        "que ya era ruido blanco, y una alerta por desviación sobre una sola serie (la latencia) detectó solo el 50 % de las fallas, "
        "porque los errores del banco y las saturaciones no mueven la latencia. Las series sirven sobre todo para planear "
        "capacidad, no para detectar.")
    d.figura(ev("H5_08_pronostico_demanda.png"),
             "Figura H5.8 – Pronóstico de la demanda con Holt-Winters frente al pronóstico ingenuo estacional (Hito 5).", 15)

    d.titulo2("6.6 Minería de textos sobre los logs (hito 5)")
    d.p("El simulador generó 107.902 líneas de log en 16 días con fallas, guardadas en MongoDB con un índice de texto. Al "
        "normalizarlas (quitando fechas, números e identificadores) quedaron reducidas a 29 plantillas. Cada minuto con mensajes "
        "WARN o ERROR se representó con TF-IDF.")
    d.tabla(["Modelo", "F1 macro (incluye “sin falla”)", "F1 del tipo de falla (minutos con falla)"],
            [["Solo métricas numéricas", "**0,939**", "0,786"],
             ["Texto: regresión logística sobre TF-IDF", "0,891", "**1,000**"],
             ["Texto + numérico", "0,937", "**1,000**"]],
            anchos=[4, 3, 3.4], titulo="Clasificación del tipo de falla con los logs.")
    d.p("El texto es el mejor para decir **qué** falla es, y las métricas son mejores para decir **si** hay una falla, porque el "
        "texto se confunde con el ruido de los minutos normales. Es lo mismo que hace un equipo de guardia: las métricas avisan y "
        "los logs explican.")

    d.titulo2("6.7 Escalabilidad con PySpark (hito 6)")
    d.p("Se repitió con pandas y con Spark (modo local, 8 hilos) el cálculo de variables temporales y KPIs sobre la telemetría "
        "multiplicada hasta 50 veces (8,64 millones de filas). Los dos motores calculan lo mismo (diferencia relativa < 1e-13).")
    d.tabla(["Factor", "Filas", "pandas (s)", "Spark (s)", "Spark / pandas"],
            [["×1", "172.800", "0,16", "4,58", "27,8"], ["×10", "1.728.000", "3,20", "15,25", "4,8"],
             ["×50", "8.640.000", "19,16", "65,94", "3,4"]],
            anchos=[1.2, 2.2, 1.8, 1.8, 2], titulo="Tiempo de pandas frente a Spark en un solo equipo.")
    d.p("**En un solo portátil, pandas fue más rápido en todos los tamaños.** Lo reportamos tal cual. La diferencia sí se cierra: "
        "al multiplicar los datos por 50, el tiempo de pandas creció unas 116 veces y el de Spark unas 14. El límite real de "
        "pandas es la memoria: con telemetría por segundo serían unos 37 GB, que no caben en 20 GB de RAM. Spark queda listo para "
        "ese caso.")
    d.figura(ev("H6_01_escalabilidad.png"),
             "Figura H6.1 – Tiempo y rendimiento de pandas frente a Spark según el tamaño de los datos (Hito 6).", 15)

    d.titulo2("6.8 Recomendador de acciones (hito 6)")
    d.p("Para responder “¿y ahora qué hago?”, se definió un runbook con una acción por tipo de falla (RB-01 a RB-04, y RB-00 para "
        "escalar lo desconocido) y un recomendador que vota entre cuatro fuentes: k vecinos más cercanos (k = 5) sobre 12 síntomas "
        "de los primeros minutos (peso 0,5), las reglas de asociación (0,2), el grupo de K-means (0,2) y el clasificador de logs "
        "(0,6 por su probabilidad). Si el incidente está muy lejos de todos los conocidos, se marca como nuevo y se recomienda escalar.")
    d.p("Con 3 minutos de incidente, el recomendador eligió la acción correcta en el **100 %** de las fallas de prueba (desde el "
        "minuto 2) y en el 84,6 % de las de los escenarios no vistos: 9 de las 13 fallas nuevas se escalaron, como corresponde, y "
        "4 se confundieron con latencia. En 10 escenarios nuevos con logs, acertó el 84,8 % sin logs y el **100 %** con logs.")


def ventas(d):
    d.titulo1("7. Módulo Ventas: minería de datos para el pequeño negocio")
    d.p("El Monitoreo usa datos simulados. Para Ventas quisimos datos reales y un problema que cualquier negocio entiende: "
        "**¿cuánto voy a vender?** El pronóstico es aprendizaje supervisado sobre datos que ya existen: la respuesta (la venta "
        "real de cada semana) viene en la historia, y los modelos aprenden de ella. Las semanas anormales y los segmentos son "
        "minería no supervisada sobre los mismos datos.")

    d.titulo2("7.1 Datos")
    d.p("Usamos el dataset “Retail Data Analytics” de Kaggle, en la versión del repositorio del curso: la venta semanal de 45 "
        "tiendas anónimas de EE. UU. (tipos A, B y C) en 81 departamentos, del 5 de febrero de 2010 al 26 de octubre de 2012. Son "
        "421.570 filas y US$ 6.737 millones. El repositorio del curso traía trampas que se corrigieron en el ELT: 4.226 filas "
        "duplicadas, 41.705 marcas de festivo vacías y 6 tiendas sin tamaño. En Kaggle la licencia es CC0, pero su descripción es "
        "la de una competencia de Kaggle con reglas de uso limitadas, así que los datos se usan solo con fines académicos y no "
        "se redistribuyen. Cualquier fuente se convierte primero a un **formato mínimo** (fecha, categoría y ventas), el mismo "
        "que después usa una tienda pequeña.")

    d.titulo2("7.2 Pronóstico supervisado de la semana siguiente: XGBoost y árbol de decisión")
    d.p("Para cada tienda y departamento se pronostica la venta de la semana siguiente con 20 variables: las ventas de las "
        "semanas anteriores (1, 2, 3 y hace un año), los promedios de 4 y 13 semanas, el calendario (festivos, Acción de Gracias, "
        "semana antes de Navidad) y la tienda. Se valida en 3 cortes de 13 semanas, siempre con datos hasta la semana anterior, "
        "y se mide con el WMAE de la competencia de Kaggle (error absoluto promedio, con las semanas festivas pesando 5).")
    d.p("XGBoost pierde en el fin de año, porque solo vio una Navidad. Por eso el **sistema combinado** usa la regla “igual que "
        "hace un año” en temporada alta y XGBoost el resto del año. Para el **árbol de decisión** usamos las mismas variables, "
        "cortes y métrica, y su profundidad se eligió en cada corte con las 13 semanas anteriores, sin mirar la prueba.")
    d.tabla(["Modelo (WMAE promedio de los 3 cortes)", "WMAE", "Frente a la mejor regla ingenua"],
            [["Mejor regla ingenua (semana pasada o año pasado)", "1.944", "—"],
             ["Árbol de decisión de profundidad 3 (legible)", "4.281", "+120 %"],
             ["Árbol de decisión ajustado (profundidad 15)", "2.396", "+23 %"],
             ["Árbol + regla de temporada alta", "1.802", "−7 %"],
             ["XGBoost solo", "1.733", "−11 %"],
             ["**XGBoost + regla de temporada alta (en uso)**", "**1.587**", "**−18 %**"]],
            anchos=[5, 1.6, 3.4], titulo="Pronóstico de la semana siguiente: modelos supervisados frente a la regla ingenua.",
            nota="La columna compara con el promedio del WMAE de la mejor regla de cada corte (1.944). La mejora del sistema en uso, "
                 "calculada corte por corte, es de 19,6 % en promedio.")
    d.figura(ev("V2b_02_arbol_profundidad_3.png"),
             "Figura V2b.2 – Árbol de decisión de profundidad 3 para la venta de la semana siguiente: cada hoja es una regla "
             "(Ventas 2b).", 16)
    d.p("El árbol de profundidad 3 se lee de arriba abajo. La primera pregunta es si el **promedio de las últimas 4 semanas** "
        "pasa de US$ 33.387; después mira la **venta de la semana pasada** y el **promedio de 13 semanas**. El 44,5 % de los casos "
        "cae en la hoja de los departamentos que venden poco (promedio ≤ US$ 33.387 y semana pasada ≤ US$ 4.690), donde "
        "pronostica US$ 1.583. En el árbol ajustado, el promedio de 4 semanas pesa el 66 % de la importancia, el de 13 semanas el "
        "15 % y la semana pasada el 12 %. **El pronóstico depende sobre todo de cuánto se vendió hace poco**, que es lo que un "
        "tendero intuye, pero medido.")
    d.figura(ev("V2b_01_arbol_frente_a_xgboost.png"),
             "Figura V2b.1 – Error del árbol de decisión, de XGBoost y de la mejor regla ingenua en cada corte de validación "
             "(Ventas 2b).", 15.5)
    d.p("**Qué aprendimos del árbol.** Un solo árbol es un buen modelo para **entender**, pero no para **pronosticar**: solo, "
        "se equivoca un 23 % más que la mejor regla (sobre todo en fin de año, donde llega a 4.023 frente a 2.254), y su versión "
        "legible duplica el error. XGBoost, que suma cientos de árboles que se corrigen entre sí, es el que se usa. El árbol queda "
        "en el registro de modelos como componente, y el portal muestra su comparación y sus reglas.")

    d.titulo2("7.3 Semanas anormales y segmentación")
    d.p("Con anomalías inyectadas en el 3 % de 2012, una **regla doble** (comparar cada semana con el año pasado **y** con las "
        "últimas 5 semanas, en la escala de cada tienda) detectó el 82 % con 0,56 falsas alarmas por tienda y año, frente al 61 % "
        "de la regla del 20 %. En los datos reales, el 59 % de las 56 alertas cayó cerca de fechas que el dataset no marca, como "
        "Semana Santa. El k-means de tiendas solo encontró 2 grupos claros (silueta de 0,46), y para los departamentos fue más "
        "útil el **ABC-XYZ**: 29 departamentos hacen el 80,6 % de la venta, y el pronóstico se equivoca 8,5 % en los A y 21 % en los C.")

    d.titulo2("7.4 Mi negocio: el pronóstico para una tienda pequeña")
    d.p("En el portal, una tienda sube su archivo (fecha, categoría y ventas, como lo exporta Excel en Colombia). Para cada "
        "categoría se prueban cuatro métodos con validación por cortes (repetir la semana pasada, promedio de 4 semanas, "
        "Holt-Winters y promedio + **calendario colombiano**) y se elige el que menos se equivocó. El calendario tiene los 18 "
        "festivos de la Ley 51 de 1983, los días de pago de quincena, la prima de junio y diciembre, los puentes y la Navidad, y "
        "su efecto se estima con la propia historia del negocio.")
    d.tabla(["Prueba (ventanas que el sistema no vio)", "Sistema", "Repetir la semana pasada"],
            [["Tienda de barrio simulada, 6 ventanas de 14 días", "13,4 %", "20,4 %"],
             ["6 tiendas tipo C reales, 3 ventanas de 4 semanas", "5,7 %", "8,2 %"]],
            anchos=[5.4, 2.2, 2.8], titulo="Error del pronóstico de Mi negocio (WAPE).")
    d.figura(ev("V4_02_efectos_calendario.png"),
             "Figura V4.2 – Efecto de las fechas colombianas estimado con la historia frente al puesto en la simulación "
             "(Ventas 4).", 11)
    d.p("El sistema recupera los efectos que pusimos en la simulación con un error medio de 0,056: por ejemplo, la quincena de "
        "abarrotes (1,30) sale 1,28. Lo más difícil es la **Navidad**: sin un diciembre anterior en la historia no se puede "
        "aprender, y la ventana de Navidad fue la peor (19,7 %). En los datos reales de EE. UU. el calendario colombiano no ayuda, "
        "como se esperaba, y la selección casi no lo elige.")

    d.titulo2("7.5 Proyección a 3 y 6 meses con la Tienda La Esquina")
    d.p("Para planear un semestre se proyecta la venta mes a mes con el promedio de dos métodos: el año anterior multiplicado por "
        "el crecimiento de los últimos 90 días, y una regresión con tendencia, día de la semana y calendario colombiano, "
        "proyectada día por día. El rango sale del error al proyectar los 6 meses anteriores sin verlos.")
    d.tabla(["Mediana de las 45 tiendas (error mes a mes)", "Igual que el año anterior", "Proyección en uso", "Real dentro del rango a 3 meses"],
            [["Enero a junio de 2012", "3,5 %", "**2,4 %**", "96 %"],
             ["Mayo a septiembre de 2012", "4,0 %", "**2,0 %**", "96 %"]],
            anchos=[3.8, 2.2, 2, 2.4], titulo="Proyección mensual en meses que el sistema no vio (datos reales).")
    d.figura(ev("V4b_02_proyeccion_kaggle.png"),
             "Figura V4b.2 – Error mes a mes de cada método de proyección en las 45 tiendas, en dos pruebas sin ver los meses "
             "proyectados (Ventas 4b).", 15.5)
    d.p("Una primera versión elegía “el mejor método” con la validación y salió peor (3,1 %), porque la validación caía en otra "
        "temporada. La regla del promedio se decidió después de ver esa prueba y la confirmó la segunda. Para que el proyecto se "
        "pueda probar sin datos propios, el portal muestra al entrar la **Tienda La Esquina**, una tienda de barrio simulada con "
        "10 categorías y casi 3 años de ventas por turno, sin subir ningún archivo: pronóstico de 14 días con un error esperado "
        "de 12,9 %, quincena +21 % y una proyección de diciembre de 2026 a mayo de 2027 validada con 1,1 % de error mes a mes.")

    d.titulo2("7.6 Gobernanza del módulo")
    d.p("La ficha del modelo de Ventas revisa si el pronóstico funciona peor en algún grupo. Las tiendas pequeñas (tipo C) tienen "
        "el error más bajo (6,9 %); donde menos aporta es en las semanas festivas (11,1 %) y en temporada alta (12,8 %, sin "
        "mejora sobre la regla). Los datos son estables frente al primer año (PSI ≤ 0,05), y un escenario de inflación de 6 % con "
        "10 % más de demanda lleva la venta por tienda a deriva moderada (0,14). El archivo que sube una tienda se procesa en "
        "memoria y no se guarda.")


def despliegue(d):
    d.titulo1("8. Despliegue, operación y gobernanza")
    d.titulo2("8.1 API segura y portal")
    d.p("Los modelos se sirven con una API en FastAPI que combina cuatro piezas: la **detección temporal** (estado `incidente`), "
        "la **anticipación** y **LOF** (estado `riesgo`) y el **recomendador**. Tiene tres roles (admin, operador y analista), "
        "contraseñas con argon2id, tokens JWT de 30 minutos, bloqueo por fuerza bruta, validación estricta de la entrada con "
        "pydantic, cabeceras de seguridad y una auditoría en MongoDB que guarda quién pidió cada predicción y con qué versión "
        "exacta de los modelos.")
    d.p("El **portal web**, servido por la misma API, tiene tres módulos. **Monitoreo** muestra los SLI del día frente a los SLO, "
        "el modelo frente al umbral fijo y los incidentes con la acción recomendada, y puede reproducir el día minuto a minuto. "
        "**Ventas** muestra el pronóstico, la comparación con el árbol de decisión y sus reglas, las semanas anormales y el "
        "ABC-XYZ. **Mi negocio** muestra la Tienda La Esquina sin subir nada, o el archivo propio de una tienda. En un equipo "
        "recién instalado, si la base no tiene usuarios, el portal pide crear el primer administrador (solo desde el mismo "
        "equipo), para que nadie dependa de una contraseña del computador original.")
    d.titulo2("8.2 MLOps: registro de modelos y deriva")
    d.p("Un registro guarda, para cada modelo, su versión, la huella SHA-256 del archivo, la huella de los datos de entrenamiento, "
        "el entorno y las métricas **recalculadas** desde el propio archivo. La API no carga un modelo cuya huella no coincida con "
        "el registro, porque abrir un archivo `.joblib` ejecuta código. Para vigilar la deriva se calcula el PSI de cada variable: "
        "los conjuntos del proyecto son estables (PSI ≤ 0,03), pero en un escenario de crecimiento del 30 % la demanda y las "
        "latencias derivan con fuerza. La detección sigue encontrando el 100 % de las fallas, pero sus falsas alarmas suben de "
        "0,05 a 3,1 por día. Si la plataforma crece, hay que reentrenar, y el PSI lo avisa antes.")
    d.figura(ev("H7_04_deriva_psi.png"),
             "Figura H7.4 – Deriva de datos (PSI) frente a entrenamiento en validación, prueba, no vistos y un escenario de crecimiento del 30 % (Hito 7).", 15)
    d.titulo2("8.3 Ficha del modelo, sesgos y gobernanza")
    d.p("La ficha del modelo resume qué hace cada pieza, sus métricas, sus limitaciones y para qué **no** se debe usar (no evalúa "
        "personas ni decide sobre clientes o transacciones). Como en los datos no hay personas, el análisis de sesgos comparó "
        "contextos de operación: quincena frente a día normal, franjas horarias y tipos de falla.")
    d.tabla(["Prueba", "Falsas alarmas/día en quincena", "En día normal", "Fallas detectadas quincena / normal"],
            [["Umbral fijo", "**5,40**", "0,62", "84,6 % / 86,1 %"],
             ["Detección temporal", "0,00", "0,06", "100 % / 100 %"],
             ["Anticipación", "0,60", "0,50", "100 % / 97,2 %"],
             ["LOF", "0,20", "0,31", "100 % / 97,2 %"]],
            anchos=[2.6, 2.6, 1.8, 3.4], titulo="Análisis de sesgos por tipo de día en prueba.")
    d.p("Los modelos en producción no tienen una brecha importante entre quincena y día normal (como mucho 0,11 falsas alarmas por "
        "día, con intervalos de confianza que incluyen el cero). El que tiene sesgo es el umbral fijo. La gobernanza definió "
        "responsabilidades (quien entrena no aprueba), el ciclo de vida de los modelos, criterios para pasar a producción y el "
        "manejo de los datos personales de la auditoría según la Ley 1581 de 2012.")
    d.titulo2("8.4 Pruebas de seguridad, runbook y postmortem")
    d.p("Escribimos 44 pruebas de seguridad organizadas según el OWASP API Security Top 10 (2023). Encontraron dos fallos reales "
        "que se corrigieron: la API aceptaba `NaN` e `Infinity` y respondía con un error 500, y los errores de validación repetían "
        "lo que mandó el cliente. Con las pruebas de Ventas, Mi negocio, la proyección, el árbol y el primer inicio, el proyecto "
        "tiene **141 pruebas automáticas**, todas aprobadas. También se escribió un runbook para el ingeniero de guardia y dos "
        "postmortems.")
    d.figura(ev("H7_06_linea_tiempo_incidente.png"),
             "Figura H7.6 – Línea de tiempo del incidente INC-2026-001 (saturación en quincena, `esc_0015`, 18:20–18:52) (Hito 7).", 14.5)
    d.p("El postmortem INC-2026-001 resume en un caso lo que el proyecto midió en promedio. En una saturación en quincena, el pool "
        "llegó al 86 % pero la latencia p95 nunca pasó de 759 ms, así que **el umbral fijo no se disparó**. La anticipación y LOF "
        "avisaron a las 18:14, **6 minutos antes del inicio**, gracias a un precursor en el pool; la detección lo confirmó a las "
        "18:21 y el recomendador sugirió la acción correcta desde el minuto 2.")


def discusion(d):
    d.titulo1("9. Discusión")
    d.titulo2("9.1 Respuesta a las preguntas de investigación")
    d.p("**Monitoreo.** Sí: en este gemelo digital, la minería de datos detecta y anticipa los incidentes mejor que la alerta por "
        "umbral fijo en las tres medidas propuestas.")
    d.tabla(["Medida", "Umbral fijo", "Mejor resultado con minería de datos"],
            [["Fallas detectadas (prueba)", "85,7 %", "100 % (XGBoost, detección temporal)"],
             ["Saturaciones detectadas", "53,3 %", "100 %"],
             ["Falsas alarmas por día", "1,76 (5,40 en quincena)", "0,05 (detección temporal), 0 en quincena"],
             ["MTTD", "1,48 min", "−0,86 min (anticipación + detección)"],
             ["Fallas con precursor avisadas antes", "31,4 %", "82,9 % (anticipación temporal)"],
             ["Falla nunca vista (no vistos)", "88,5 %", "100 % (LOF, sin etiquetas)"]],
            anchos=[3.4, 2.6, 4.4], titulo="Comparación final con la alerta por umbral fijo.")
    d.p("**Ventas.** Sí, con matices. El modelo supervisado que mejor funciona es XGBoost con la regla de hace un año en "
        "temporada alta: le gana a la mejor regla ingenua en los 3 cortes (19,6 % en promedio). El árbol de decisión responde "
        "la otra mitad de la pregunta, la de **por qué**: muestra que el pronóstico depende sobre todo del promedio reciente. "
        "Para la tienda pequeña, el pronóstico corto y la proyección de 3 y 6 meses le ganan a repetir la semana o el año "
        "anterior, también con datos reales.")
    d.titulo2("9.2 Estado de las hipótesis")
    d.tabla(["Hipótesis", "Resultado", "Evidencia principal"],
            [["H1. Las variables temporales permiten anticipar", "Confirmada",
              "82,9 % de las fallas con precursor avisadas unos 4 min antes, con 0,52 falsas alarmas/día"],
             ["H2. Un detector sin etiquetas encuentra fallas nuevas", "Confirmada",
              "LOF: 100 % en no vistos; Isolation Forest: 72,9 % de las ventanas reales del NAB"],
             ["H3. Los incidentes se agrupan por causa", "Confirmada, con un matiz",
              "Homogeneidad 0,956; los grupos separan además la severidad"]],
            anchos=[3.6, 2, 4.8], titulo="Resumen de las hipótesis.")
    d.titulo2("9.3 Lo que no funcionó")
    d.p("Reportamos también los resultados negativos, porque forman parte de la evidencia:")
    d.lista(["**Un solo árbol de decisión** pronostica peor que la mejor regla ingenua (23 % más error), sobre todo en fin de año, y su versión legible de profundidad 3 duplica el error. Sirve para explicar, no para pronosticar.",
             "**XGBoost solo pierde en el fin de año**, porque vio una sola Navidad; por eso se combina con la regla de hace un año. El contexto económico (IPC, desempleo, combustible) empeoró el pronóstico.",
             "**Elegir “el mejor método” para proyectar 6 meses** salió peor que promediar dos métodos, porque la validación caía en otra temporada.",
             "**El calendario colombiano no ayuda con datos de EE. UU.**, como era de esperar, y sin un diciembre anterior no se puede aprender la Navidad.",
             "**Isolation Forest en el simulador** detectó solo el 57 % de las fallas, aunque con los datos reales del NAB superó con claridad a la regla simple.",
             "**ARIMA** no mejoró a Holt-Winters, y una alerta sobre una sola serie no pasó del 50 % de fallas detectadas.",
             "**Spark** fue más lento que pandas en todos los tamaños probados en un solo equipo.",
             "**Las fallas abruptas** (sin precursor) no se pudieron anticipar con ningún método.",
             "**El recomendador sin logs** confundió 4 de las 13 fallas nuevas con latencia.",
             "**Las reglas de asociación solas** aciertan poco como recomendador (cerca del 50 %); sirven más para explicar."])
    d.p("Además, los resultados del Monitoreo se deben leer sabiendo que vienen de datos simulados, igual que la Tienda La "
        "Esquina; los datos de Ventas sí son reales, pero de tiendas grandes de EE. UU.")


def conclusiones(d):
    d.titulo1("10. Conclusiones")
    d.lista(["La minería de datos le ganó a las reglas simples en los dos módulos: en el Monitoreo, a la alerta por umbral fijo, "
             "y en Ventas, a repetir la semana o el año anterior. Cada tarea aportó algo distinto: la clasificación detecta, lo "
             "no supervisado encuentra lo que nunca se vio, el agrupamiento explica la causa y la regresión pronostica.",
             "Un gemelo digital permitió estudiar la detección de incidentes con etiquetas exactas, algo imposible con los datos "
             "de una plataforma real, y producir un dataset reproducible de 172.800 minutos y 289 fallas.",
             "La alerta por umbral fijo tiene dos debilidades medibles: no ve las fallas “silenciosas” (detecta el 53 % de las "
             "saturaciones) y se confunde con la demanda de quincena (5,4 falsas alarmas por día).",
             "Los modelos supervisados resuelven las dos: XGBoost detecta el 100 % de las fallas con 0,24 falsas alarmas por día, y "
             "con variables temporales se llega a 0,05.",
             "Las tres hipótesis se confirmaron: las variables temporales permiten anticipar (H1), un detector sin etiquetas encuentra "
             "fallas nuevas (H2) y los incidentes se agrupan por causa (H3).",
             "No todo sirve para todo: las series de tiempo sirven para planear capacidad, el texto para diagnosticar el tipo de falla "
             "y Spark solo vale la pena cuando los datos no caben en memoria.",
             "Llevar los modelos a producción exige tanto trabajo como entrenarlos: seguridad, trazabilidad, monitoreo de deriva, "
             "análisis de sesgos y pruebas. Esos controles encontraron errores que ninguna métrica del notebook habría mostrado.",
             "En Ventas, el aprendizaje supervisado sobre datos históricos pronostica la venta de la semana siguiente un 19,6 % "
             "mejor que las reglas de un negocio sin modelo. El árbol de decisión no gana, pero explica: casi todo depende de cuánto "
             "se vendió hace poco.",
             "La minería de datos sí se puede llevar a una tienda pequeña: con un CSV y el calendario colombiano, el portal da un "
             "pronóstico de 14 días y una proyección de 3 y 6 meses con un rango que, en datos reales, contiene la venta del "
             "trimestre en el 96 % de los casos."],
            numerada=True)
    d.titulo2("Trabajo futuro")
    d.lista(["Probar Mi negocio con las ventas reales de varias tiendas de barrio colombianas.",
             "Agregar datos de tiquetes para analizar canasta (reglas de asociación) y clientes (RFM).",
             "Validar los modelos supervisados del Monitoreo con telemetría real de una plataforma, aunque sea con pocas fallas etiquetadas.",
             "Guardar dentro de cada artefacto la regla de decisión completa (umbral, minutos seguidos y objetivo).",
             "Mostrar en el tablero qué variables provocaron cada alerta de riesgo.",
             "Agregar al despliegue HTTPS, un límite global de intentos por IP, revocación de tokens y análisis de dependencias.",
             "Simular más servicios conectados entre sí y fallas combinadas."])


def referencias(d):
    d.titulo1("Referencias")
    refs = [
        "Agrawal, R. y Srikant, R. (1994). Fast algorithms for mining association rules. En *Proceedings of the 20th International Conference on Very Large Data Bases* (pp. 487–499).",
        "Beyer, B., Jones, C., Petoff, J. y Murphy, N. R. (Eds.). (2016). *Site Reliability Engineering: How Google runs production systems*. O’Reilly Media.",
        "Breiman, L., Friedman, J. H., Olshen, R. A. y Stone, C. J. (1984). *Classification and regression trees*. Wadsworth.",
        "Breunig, M. M., Kriegel, H.-P., Ng, R. T. y Sander, J. (2000). LOF: Identifying density-based local outliers. En *Proceedings of the 2000 ACM SIGMOD International Conference on Management of Data* (pp. 93–104).",
        "Chapman, P., Clinton, J., Kerber, R., Khabaza, T., Reinartz, T., Shearer, C. y Wirth, R. (2000). *CRISP-DM 1.0: Step-by-step data mining guide*. SPSS.",
        "Chen, T. y Guestrin, C. (2016). XGBoost: A scalable tree boosting system. En *Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining* (pp. 785–794).",
        "Congreso de Colombia. (1983). *Ley 51 de 1983, por la cual se traslada el descanso remunerado de algunos días festivos*.",
        "Congreso de Colombia. (2012). *Ley Estatutaria 1581 de 2012, por la cual se dictan disposiciones generales para la protección de datos personales*.",
        "Grieves, M. y Vickers, J. (2017). Digital twin: Mitigating unpredictable, undesirable emergent behavior in complex systems. En F.-J. Kahlen, S. Flumerfelt y A. Alves (Eds.), *Transdisciplinary perspectives on complex systems* (pp. 85–113). Springer.",
        "He, P., Zhu, J., Zheng, Z. y Lyu, M. R. (2017). Drain: An online log parsing approach with fixed depth tree. En *2017 IEEE International Conference on Web Services (ICWS)* (pp. 33–40).",
        "Hyndman, R. J. y Athanasopoulos, G. (2021). *Forecasting: Principles and practice* (3.ª ed.). OTexts.",
        "Lavin, A. y Ahmad, S. (2015). Evaluating real-time anomaly detection algorithms: The Numenta Anomaly Benchmark. En *2015 IEEE 14th International Conference on Machine Learning and Applications (ICMLA)* (pp. 38–44).",
        "Liu, F. T., Ting, K. M. y Zhou, Z.-H. (2008). Isolation forest. En *2008 Eighth IEEE International Conference on Data Mining* (pp. 413–422).",
        "Mitchell, M., Wu, S., Zaldivar, A., Barnes, P., Vasserman, L., Hutchinson, B., Spitzer, E., Raji, I. D. y Gebru, T. (2019). Model cards for model reporting. En *Proceedings of the Conference on Fairness, Accountability, and Transparency* (pp. 220–229).",
        "OWASP Foundation. (2023). *OWASP API Security Top 10 – 2023*.",
        "Pedregosa, F. et al. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research, 12*, 2825–2830.",
        "Rousseeuw, P. J. (1987). Silhouettes: A graphical aid to the interpretation and validation of cluster analysis. *Journal of Computational and Applied Mathematics, 20*, 53–65.",
        "Singh, M. (2017). *Retail Data Analytics: Historical sales data from 45 stores* [Conjunto de datos]. Kaggle. Versión usada: repositorio del curso maxiarmesto/retail_data_analytics (GitHub).",
        "Siddiqi, N. (2006). *Credit risk scorecards: Developing and implementing intelligent credit scoring*. Wiley.",
        "Zaharia, M. et al. (2016). Apache Spark: A unified engine for big data processing. *Communications of the ACM, 59*(11), 56–65.",
    ]
    for r in refs:
        d.parrafo(r, "Normal", despues=100)


def anexos(d):
    d.titulo1("Anexo A. Evidencias del proyecto")
    d.p("Todas las evidencias están en la carpeta `docs/evidencias/` del repositorio. El prefijo indica el hito o la fase en la que "
        "se produjeron. Las marcadas con † aparecen en el cuerpo de este informe.")
    filas = [
        ["F2.1 – F2.6", "Simulación base, simulación con fallas, detalle de fallas, patrón de demanda, firmas de falla†, diagnóstico del umbral"],
        ["F3.1 – F3.8", "Desbalance, distribuciones, variables por tipo de falla, estacionalidad, correlaciones, antes del incidente, series del NAB"],
        ["H2.1", "Arquitectura lakehouse†"],
        ["H3.1 – H3.10", "Partición, regularización, curva PR de la logística, regresión de latencia, sobreajuste del árbol, árbol de profundidad 3, "
                         "comparación en validación, importancia de variables, matrices de confusión, resultados en prueba†"],
        ["H4.1 – H4.9", "Puntajes de anomalía, falla no vista†, Isolation Forest en el NAB, PCA (varianza y minutos), codo y silueta, "
                        "clusters frente al tipo†, dendrograma, reglas de asociación"],
        ["H5.1 – H5.13", "Anticipación†, minutos de anticipación, ejemplo, importancia temporal, serie continua, descomposición, ACF/PACF, "
                         "pronóstico de demanda†, alerta por desviación, ejemplo de logs, plantillas por falla, matriz NLP, términos por falla"],
        ["H6.1 – H6.4", "Escalabilidad†, recomendador por minutos, matriz del recomendador, aporte de los logs"],
        ["H7.1 – H7.7", "Tablero general, recomendación en el tablero, alertas en el tablero, deriva PSI†, sesgos por quincena, "
                        "línea de tiempo del postmortem†, salida de las pruebas"],
        ["V2.1 – V2.4, V2b.1 – V2b.3", "Validación por cortes, WMAE por corte, fin de año, importancia; árbol frente a XGBoost†, "
                                       "árbol de profundidad 3†, importancia del árbol"],
        ["V3.1 – V3.5", "Detección de anomalías, semanas anormales reales, segmentos de tiendas, ABC-XYZ, error por clase"],
        ["V4.1 – V4.3, V4b.1 – V4b.3", "Navidad de la tienda simulada, efectos del calendario†, tiendas pequeñas; proyección del "
                                       "ejemplo, proyección en las 45 tiendas†, proyección de la cadena"],
        ["V5.1 – V5.2", "Error del pronóstico por subgrupo, deriva de los datos de Ventas"],
    ]
    d.tabla(["Evidencias", "Contenido"], filas, anchos=[1.8, 8.6], titulo="Inventario de evidencias por hito.")
    d.titulo2("Anexo B. Cómo reproducir el proyecto")
    d.p("El repositorio (privado) está en GitHub: https://github.com/afyepesc-tech/gemelo-digital. El archivo `INSTALACION.md` "
        "explica cómo levantar todo en un equipo nuevo. El camino corto es un solo comando:")
    d.lista(["`powershell -ExecutionPolicy Bypass -File scripts\\primer_inicio.ps1 -Reconstruir -Abrir`: crea el entorno de "
             "Python y la clave de la API, enciende MongoDB, reconstruye datos y modelos (notebooks 03 a 16) y abre el portal.",
             "La primera vez, el portal pide crear el usuario administrador del equipo.",
             "`python -m pytest tests -v` comprueba todo (141 pruebas)."], numerada=True)
    d.p("Como todas las semillas son fijas, los datos y los resultados regenerados son idénticos a los de este informe.")
    d.titulo2("Anexo C. Documentos de cada hito")
    d.tabla(["Documento", "Contenido"],
            [["docs/00_plan_proyecto.md", "Plan en 8 hitos"], ["docs/01_comprension_negocio.md", "Comprensión del negocio, SLI/SLO y criterios de éxito"],
             ["docs/02_simulador.md", "Gemelo digital y validación"], ["docs/03_comprension_datos.md", "Análisis exploratorio"],
             ["docs/04_arquitectura_datos.md", "Lakehouse, ELT y calidad"], ["docs/05_primer_modelo.md", "Modelos supervisados"],
             ["docs/06_aprendizaje_no_supervisado.md", "Anomalías, PCA, clustering y reglas"],
             ["docs/07_variables_temporales_texto.md", "Anticipación, series de tiempo y NLP"],
             ["docs/08_escalabilidad.md", "PySpark y recomendador"], ["docs/09_api_tablero_mlops_gobernanza.md", "Despliegue y gobernanza"],
             ["docs/ficha_modelo.md, gobernanza_etica.md", "Ficha del modelo, sesgos y gobernanza"],
             ["docs/pruebas_seguridad.md, runbook.md, postmortem.md", "Pruebas de seguridad, operación y postmortems"],
             ["docs/ficha_modelo_ventas.md", "Ficha del modelo de Ventas: subgrupos, deriva, privacidad y licencia"],
             ["docs/ejemplos/LEEME.md", "La Tienda La Esquina (simulada) y lo que tiene escondido"]],
            anchos=[4.2, 6.2], titulo="Documentos de apoyo en el repositorio.")


def main():
    d = Documento(TITULO, AUTORES)
    portada(d)
    resumen(d)
    contenido(d)
    introduccion(d)
    problema(d)
    marco(d)
    metodologia(d)
    datos(d)
    resultados(d)
    ventas(d)
    despliegue(d)
    discusion(d)
    conclusiones(d)
    referencias(d)
    anexos(d)
    d.guardar(SALIDA, encabezado="Mi Tienda Inteligente · Informe final")
    print(f"Guardado: {SALIDA} ({len(d.imagenes)} figuras, {d.n_tablas} tablas)")


if __name__ == "__main__":
    main()
