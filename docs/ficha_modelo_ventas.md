# Ficha del modelo: módulo Ventas (pronóstico, semanas anormales, segmentos y Mi negocio)

**Proyecto:** Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Ventas
**Materia:** Minería de datos, Universidad San Mateo
**Integrantes:** Andres Felipe Yepes Castillo, Yurley Molina González
**Paso:** V5 (gobernanza del módulo Ventas)
**Fecha:** diciembre de 2026

Esta ficha sigue el mismo formato de la del Monitoreo (`docs/ficha_modelo.md`): qué hace cada pieza, con qué datos, qué tan bien funciona, dónde funciona peor y para qué **no** se debe usar.

---

## 1. Qué es el módulo

Tiene dos partes que funcionan distinto:

| Parte | Pieza | Qué responde | Cómo funciona | En el registro |
|---|---|---|---|---|
| **Cadena de 45 tiendas** (datos de Kaggle) | Pronóstico | ¿Cuánto venderá cada tienda y departamento la semana siguiente? | XGBoost con 20 variables (rezagos, medias, calendario); en temporada alta usa la regla "igual que hace un año" | `modelo_pronostico_ventas` 1.0.0 (`5debafc9`) |
| | Semanas anormales | ¿Esta semana de esta tienda fue rara? | Regla doble: frente al año pasado **y** frente a las últimas 5 semanas, más el cambio en la mezcla de departamentos | `modelo_anomalias_ventas` 1.0.0 (`1fde1879`) |
| | Segmentos y ABC-XYZ | ¿Qué tiendas se parecen? ¿Qué departamentos importan y qué tan estables son? | k-means (k = 2) sobre 9 rasgos; ABC 80/95 % y XYZ por coeficiente de variación | `modelo_segmentos_ventas` 1.0.0 (`635d8908`) |
| **Mi negocio** (el archivo que sube cada usuario) | Pronóstico de 14 días o 4 semanas | ¿Cuánto venderé en los próximos días? | Para cada categoría prueba 4 métodos con validación por cortes y elige el mejor | No hay un modelo fijo: se ajusta con cada archivo |
| | Proyección a 3 y 6 meses | ¿Cuánto venderé por mes en el semestre? | Promedio de "año anterior + crecimiento" y "tendencia + día de la semana + calendario colombiano" | No hay un modelo fijo |

La diferencia importa para la gobernanza. Los tres modelos de la cadena están entrenados, registrados con su huella SHA-256 y se vigilan con deriva. En **Mi negocio** no hay un modelo entrenado de antemano: cada archivo trae su propia historia, el sistema ajusta y valida con ella y muestra ese error. Por eso allí la validación se hace en cada uso, no una sola vez.

## 2. Uso previsto

- **Usuarios:** quien planea la venta de un negocio. Puede ser el analista de una cadena o el dueño de una tienda pequeña que sube su propio archivo.
- **Para qué sirve:** pedir mercancía (cuánto se venderá la semana que viene), planear el flujo de caja del semestre, revisar semanas raras (¿se cayó algo?) y decidir qué categorías cuidar (ABC-XYZ).
- **Entrada:** ventas por fecha y categoría (formato mínimo de `ventas/formato.py`). En Mi negocio, un CSV de máximo 5 MB.

## 3. Usos fuera de alcance

- **No evalúa personas.** No mide a vendedores, cajeros ni administradores, y no se debe usar para fijar metas individuales o sanciones.
- **No decide créditos ni precios.** Una proyección no es una garantía de ingresos y no sirve como soporte para pedir un préstamo.
- **No sirve para un negocio con menos de 8 semanas de historia**, ni para proyectar meses con menos de un año.
- **No conoce lo que no está en los datos:** un competidor nuevo, una obra en la calle, un producto nuevo o un cambio de precios. Eso lo tiene que ajustar la persona.
- **Los resultados de la cadena son de tiendas de EE. UU. en dólares (2010-2012).** No se deben leer como cifras de un negocio colombiano.

## 4. Datos

| Fuente | Contenido | Uso |
|---|---|---|
| Retail Data Analytics (Kaggle), versión del repositorio del curso `maxiarmesto/retail_data_analytics` | 421.570 filas: venta semanal de 45 tiendas anónimas de EE. UU. × 81 departamentos, del 5 de febrero de 2010 al 26 de octubre de 2012 | Entrenar y evaluar los modelos de la cadena; evaluar Mi negocio con datos reales |
| Ejemplos simulados del proyecto | Tienda de barrio (5 categorías, 2025-2026) y "Tienda La Esquina" (10 categorías, 2024-2026), con efectos conocidos | Probar el portal y comprobar si el sistema recupera los efectos que se pusieron |
| El archivo del usuario | Lo que suba en Mi negocio | Se procesa en memoria y **no se guarda** |

**Limpieza (V1):** se quitaron 4.226 filas duplicadas idénticas que traía el repositorio del curso (quedan las 421.570 del dataset original), se completaron 41.705 marcas de festivo vacías y se imputó el tamaño de 6 tiendas con la mediana de su tipo. Las 1.285 ventas negativas (devoluciones) se dejaron.

**Licencia:** ver la sección 9.

## 5. Resultados

**Pronóstico de la semana siguiente (cadena, V2).** Validación por 3 cortes de 13 semanas, pronóstico a una semana. WMAE (el error de la competencia de Kaggle, con las semanas festivas pesando 5):

| Corte | Sistema combinado | Mejor regla ingenua | Mejora |
|---|---|---|---|
| Fin de año 2011 | 2.118 | 2.254 (igual que hace un año) | 6,1 % |
| Inicio de 2012 | 1.468 | 1.928 (igual que la semana pasada) | 23,9 % |
| Final de los datos | 1.176 | 1.649 | 28,7 % |

**Semanas anormales (V3).** Con anomalías inyectadas en el 3 % de 2012: detecta el 82 %, con 0,56 falsas alarmas por tienda y año y una precisión de 0,69. La regla del 20 % frente al año pasado detecta el 61 % con el doble de falsas alarmas.

**Mi negocio (V4), en ventanas que el sistema no ve:**

| Datos | Sistema | Igual que la semana pasada |
|---|---|---|
| Tienda de barrio simulada, 6 ventanas de 14 días | 13,4 % | 20,4 % |
| 6 tiendas tipo C reales, 3 ventanas de 4 semanas | 5,7 % | 8,2 % |

**Proyección a 3 y 6 meses (V4b).** Mediana de las 45 tiendas, error mes a mes: 2,4 % en enero a junio de 2012 y 2,0 % en mayo a septiembre de 2012, frente a 3,5 % y 4,0 % de "igual que el año anterior". La venta real de 3 meses cayó dentro del rango en el 96 % de las tiendas.

## 6. Análisis por subgrupos

Con los datos de la cadena se revisó si el pronóstico de la semana siguiente funciona peor en algún grupo (`ventas/gobernanza.py`). Error relativo (WAPE) en los 3 cortes:

| Subgrupo | Sistema combinado | Mejor regla del grupo | Mejora |
|---|---|---|---|
| Tiendas tipo A (22) | 8,7 % | 11,1 % | 22 % |
| Tiendas tipo B (17) | 10,7 % | 13,8 % | 23 % |
| **Tiendas tipo C (6, las más pequeñas)** | **6,9 %** | 8,4 % | 19 % |
| Tercio más pequeño por tamaño (17) | 9,8 % | 13,2 % | 26 % |
| Tercio más grande por tamaño (13) | 8,8 % | 11,2 % | 21 % |
| Semanas normales | 8,9 % | 11,7 % | 24 % |
| **Semanas con festivo** | **11,1 %** | 12,3 % | **9 %** |
| Resto del año | 8,2 % | 10,9 % | 25 % |
| **Temporada alta** (Acción de Gracias a la primera semana de enero) | **12,8 %** | 12,8 % | **0 %** |

*Figura V5.1 – Error del pronóstico de la semana siguiente por tipo de tienda, tamaño, semana y temporada, frente a la mejor regla ingenua de cada grupo (Ventas 5).* `docs/evidencias/V5_01_subgrupos_pronostico.png`

**Conclusión:** las tiendas pequeñas no quedan peor servidas. Las tipo C tienen el error más bajo y el tercio más pequeño por tamaño tiene un error parecido al de las grandes. Donde el sistema aporta poco es en **las semanas con festivo y en temporada alta**: ahí usa a propósito la regla "igual que hace un año", porque el modelo solo vio una Navidad (V2). Para un pequeño negocio esto quiere decir que **la temporada de fin de año es la más difícil de pronosticar**. Lo mismo pasó en Mi negocio, donde la ventana de Navidad fue la peor (19,7 %).

## 7. Deriva de los datos

PSI de las variables que ve el modelo, frente al primer año (5 de febrero de 2010 a 28 de enero de 2011):

| Variable | Año 2 | 2012 | 2012 con inflación de 6 % y 10 % más de demanda |
|---|---|---|---|
| Venta semanal por tienda (log) | 0,02 | 0,03 | **0,14 (moderada)** |
| Cambio semanal | 0,01 | 0,03 | 0,03 |
| Series activas por tienda | 0,02 | 0,05 | 0,05 |
| Proporción de devoluciones | 0,00 | 0,00 | 0,00 |
| Venta por departamento (log) | 0,00 | 0,00 | 0,01 |

*Figura V5.2 – Deriva de los datos de Ventas (PSI) frente al primer año, en el año 2, en 2012 y en un escenario de inflación (Ventas 5).* `docs/evidencias/V5_02_deriva_ventas.png`

Los datos de la cadena son estables. En un escenario de inflación de 6 % con 10 % más de demanda, el nivel de venta por tienda llega a deriva moderada. Las variables relativas (el cambio semanal, la mezcla) no se mueven, porque una subida de precios pareja no cambia la forma de la venta. El pronóstico usa sobre todo rezagos (la semana pasada y las medias de 4 y 13 semanas suman el 96 % de la importancia), así que se adapta en parte solo a un cambio de nivel. Pero un modelo de árboles no extrapola por encima de lo que vio, así que **si el PSI de la venta por tienda pasa de 0,25, hay que reentrenar**.

En Mi negocio no hay deriva que vigilar, porque cada archivo se valida con su propia historia. El riesgo equivalente es un **cambio de régimen dentro del archivo**. En la "Tienda La Esquina", por ejemplo, abre un supermercado de descuento cerca. El sistema lo va absorbiendo a medida que pasan las semanas, pero al principio sobreestima.

## 8. Privacidad y seguridad

- **El archivo de Mi negocio no se guarda.** Se lee en memoria y se descarta. La auditoría solo guarda su tamaño, su extensión y los primeros 16 caracteres de su SHA-256. No guarda el nombre del archivo, que podría traer el nombre del negocio, ni su contenido.
- **Los datos de la cadena son anónimos:** tiendas numeradas, sin ubicación ni clientes. El archivo `users.csv` del repositorio del curso trae nombres de usuarios ligados a tiendas; en el lake se cambiaron por códigos anónimos (V1).
- **Límites contra abuso:** 5 MB, 200.000 filas, 30 categorías y como mucho 2 archivos a la vez. Un archivo de Excel o con formato raro responde 422 con un mensaje claro, sin repetir el contenido. La ruta pide token, igual que el resto de la API (pruebas en `tests/test_negocio.py`).
- **Un pequeño negocio real tendría datos sensibles:** su venta diaria es información comercial. Si el portal se publicara, habría que usar HTTPS y explicarle al usuario qué se hace con su archivo (Ley 1581 de 2012, si el archivo trajera datos de clientes, como cédulas en una venta fiada).

## 9. Licencia del dataset

El dataset viene del repositorio del curso, que no declara licencia. Lo revisamos en Kaggle el 14 de diciembre de 2026: "Retail Data Analytics" (usuario `manjeetsingh`) se publica con licencia **CC0: Public Domain**.

Un matiz: la descripción de Kaggle es la misma de la competencia "Walmart Recruiting – Store Sales Forecasting": 45 tiendas, cuatro festivos y semanas festivas que pesan 5 veces en la evaluación. Las reglas de esa competencia limitaban el uso de los datos a la competencia misma. Es posible que quien lo subió como CC0 no fuera el dueño original de los datos, y no lo podemos confirmar.

Por eso el proyecto:
- usa los datos solo con fines académicos;
- no los redistribuye (los CSV están en `.gitignore` y solo se descargan del repositorio del curso);
- cita siempre la fuente;
- no presenta los resultados como información de una empresa real.

Antes de usar el dataset fuera del curso habría que aclarar su origen.

## 10. Limitaciones conocidas

1. **Una sola Navidad para aprender** en la cadena: el modelo pierde en fin de año y por eso se usa la regla estacional en temporada alta.
2. **El contexto económico no ayudó:** IPC, desempleo, combustible, temperatura y descuentos empeoraron el pronóstico entre 0,1 % y 3,6 % (V2).
3. **Estructura débil en los segmentos de tiendas:** la silueta elige k = 2 (0,46), y con k ≥ 3 cae a ≤ 0,29.
4. **Las semanas anormales reales se explican sobre todo por fechas que el dataset no marca**, como Semana Santa y la semana después de Navidad. El 59 % de las 56 alertas está cerca de una de ellas.
5. **Mi negocio acepta solo CSV,** no Excel, y ventas diarias o semanales, no mensuales.
6. **La regla de la proyección a 6 meses** (promedio de B y C) se decidió después de ver la primera prueba con Kaggle; la segunda prueba la confirma.
7. **Los ejemplos de tienda de barrio son simulados:** muestran que el sistema recupera efectos conocidos, no que funcione con una tienda real.

## 11. Mantenimiento

- **Reentrenar el pronóstico de la cadena** si el PSI de la venta por tienda pasa de 0,25, si el WMAE de las últimas 13 semanas supera el de la mejor regla ingenua, o cuando haya una nueva temporada navideña en los datos.
- **Comandos:**
  - `python -m modelos.registro verificar`: huellas de los modelos.
  - `python -m ventas.gobernanza`: subgrupos y deriva.
  - `python -m ventas.evaluar_negocio` y `python -m ventas.evaluar_proyeccion`: evaluación de Mi negocio.
  - `python -m pytest tests -v`: las pruebas automáticas.
