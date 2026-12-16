# Fase 2. Simulador de la plataforma de pagos (gemelo digital)

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González
Materia de apoyo: Modelado y Simulación

## 1. Para qué sirve el simulador

No tenemos acceso a la telemetría de una plataforma de pagos real, así que construimos un modelo que se comporta como una y genera los datos que después usamos en la minería. La ventaja es que nosotros decidimos cuándo ocurre cada falla, entonces sabemos con exactitud qué minutos fueron incidente y podemos etiquetar los datos sin adivinar.

## 2. Modelo de eventos discretos

El simulador está hecho en Python con SimPy y es un modelo de colas. Cada solicitud de un cliente hace este recorrido:

1. Llega a la plataforma. Las llegadas siguen un proceso de Poisson cuya tasa cambia según la hora del día y si es día de quincena.
2. Espera un worker libre de la API (2 workers). Si en 5 s no la atiende ninguno, se abandona con error 503.
3. La aplicación la procesa.
4. Pide una conexión a la base de datos (pool de 3 conexiones). Si en 2 s no hay una libre, responde 503.
5. Si es un pago o un reembolso, consulta a la pasarela del banco. Si el banco tarda más de 3 s responde 504; el banco también puede fallar (502) o rechazar el pago por motivos de negocio (402, que no cuenta como error del servidor).

Los tiempos de servicio siguen una distribución lognormal, que es la forma típica de los tiempos de respuesta reales (la mayoría rápidos y unos pocos muy lentos).

| Parámetro | Valor |
|---|---|
| Demanda en la hora más alta | 120 solicitudes por minuto (±20 % entre escenarios) |
| Factor de quincena (días 1, 15, 16 y 30) | 1,8 |
| Mezcla de operaciones | 70 % pagos, 25 % consultas, 5 % reembolsos |
| Tiempo medio de la aplicación | 20 a 50 ms según la operación |
| Tiempo medio de la base de datos | 30 a 100 ms según la operación |
| Tiempo medio del banco | 180 ms |
| Errores normales del banco | 0,2 % |
| Rechazos de negocio | 2 % de los pagos |

Cada simulación usa una semilla fija, así que se puede repetir y da exactamente los mismos resultados. Lo comprobamos corriendo el mismo escenario en dos computadores distintos.

## 3. Fallas inyectadas

| Tipo | Qué simula | Cómo se implementa |
|---|---|---|
| latencia | Base de datos lenta | El tiempo de consulta se multiplica entre 6 y 14 veces |
| errores | Pasarela del banco con fallas | Entre 5 % y 25 % de las llamadas al banco fallan |
| saturacion | Fuga de conexiones | Un proceso toma 2 o 3 conexiones del pool y no las devuelve |
| lentitud_pasarela | Banco muy lento | El tiempo del banco se multiplica entre 4 y 10 veces y aparecen timeouts |

El cuarto tipo no se usa para entrenar. Se reserva para probar si el detector de anomalías reconoce una falla que nunca vio (hipótesis H2).

Cada falla tiene una evolución en el tiempo:
- **Precursor (70 % de las fallas):** entre 3 y 10 minutos antes del incidente hay una degradación leve que todavía no afecta al cliente. Es lo que le da al modelo la posibilidad de anticipar.
- **Inicio:** la falla llega a su punto máximo en 2 minutos.
- **Recuperación:** en el último minuto el sistema vuelve a la normalidad.

El 30 % restante son fallas abruptas, sin aviso previo, como pasa en la realidad.

## 4. Datos generados

Se generaron 120 escenarios de un día cada uno:

| Grupo | Escenarios | Contenido |
|---|---|---|
| estandar | 96 | Fallas de latencia, errores y saturación |
| normal | 12 | Sin fallas (tráfico normal para entrenar el detector de anomalías) |
| no_visto | 12 | Incluyen además la falla lentitud_pasarela |

| Resultado | Valor |
|---|---|
| Ventanas de 1 minuto | 172.800 |
| Fallas inyectadas | 289 (87 errores, 92 latencia, 97 saturación, 13 lentitud de pasarela) |
| Minutos con incidente activo | 3,89 % |
| Minutos previos a un incidente (incidente_5min) | 0,84 % |
| Ventanas en día de quincena | 27,5 % |

Todo queda guardado en MongoDB, en la base `gemelo_digital`:

| Colección | Documentos | Contenido |
|---|---|---|
| escenarios | 120 | Parámetros y resumen de cada escenario |
| telemetry | 172.800 | Variables y etiquetas por ventana de 1 minuto |
| fallas | 289 | Inicio, fin, tipo y severidad de cada falla |
| request_logs | 223.538 | Solicitudes individuales de un escenario de muestra |

Los logs individuales se guardan solo de un escenario porque de todos serían unos 20 millones de documentos, demasiado para un portátil. Para la minería se trabaja con las ventanas de 1 minuto.

## 5. Validación y calibración

Antes de pasar a la minería revisamos que el simulador se comportara de forma creíble:

| Chequeo | Resultado |
|---|---|
| Disponibilidad en escenarios sin fallas ≥ 99,5 % | 99,84 % ✔ |
| Minutos sin incidente con p95 ≤ 800 ms ≥ 99 % | 99,23 % ✔ |
| Demanda en quincena entre 1,5x y 2,1x | 1,76x ✔ |
| Minutos en incidente entre 2 % y 8 % | 3,89 % ✔ |
| La falla de latencia sube el p95 | 5,7 veces ✔ |
| La falla de errores sube la tasa de error | 10,6 % frente a casi 0 % ✔ |
| La falla de saturación sube el uso del pool | 27 veces ✔ |

Las gráficas de firmas muestran que cada tipo de falla afecta las variables de manera diferente. Por ejemplo, la saturación se nota sobre todo en el pool de la base de datos y los errores del banco casi no mueven la latencia. Esto es una buena señal para el agrupamiento (hipótesis H3).

## 6. Primer diagnóstico de la alerta por umbral fijo

Aplicamos la regla de la línea base (p95 > 800 ms o error > 2 % durante 2 minutos seguidos) sobre todo el dataset:

| Métrica | Valor |
|---|---|
| Fallas detectadas (recall) | 83,0 % |
| Tiempo medio hasta la alerta (MTTD) | 1,72 min |
| Falsas alarmas | 2,25 por día (71 % en días de quincena) |

Lo que encontramos:
- El umbral detecta todas las fallas fuertes (latencia, errores y lentitud del banco) y lo hace rápido.
- **No detecta la mitad de las saturaciones**: las de severidad 2 dejan una sola conexión libre, el servicio se vuelve más lento y frágil, pero no cruza los 800 ms ni el 2 % de error. Son incidentes "silenciosos" que solo se ven en el uso del pool.
- **La mayoría de sus falsas alarmas ocurren en quincena**, porque el aumento normal de la demanda hace que algunos minutos pasen de 800 ms sin que haya una falla.

Esto confirma que hay espacio real para que un modelo que mira varias variables a la vez mejore la detección: recuperar las saturaciones silenciosas, reducir las falsas alarmas de quincena y aprovechar los precursores para anticipar. También deja claro que en MTTD el umbral ya es rápido para las fallas fuertes, así que la ventaja del modelo, si la hay, debería venir sobre todo de la anticipación.

## 7. Archivos

| Archivo | Función |
|---|---|
| simulador/config.py | Parámetros del modelo |
| simulador/plataforma.py | Modelo de eventos discretos en SimPy |
| simulador/fallas.py | Catálogo de fallas, evolución en el tiempo y programación aleatoria |
| simulador/agregacion.py | Ventanas de 1 minuto, etiquetas y resúmenes |
| simulador/correr_base.py | Simulación sin fallas (paso 2.1) |
| simulador/correr_fallas.py | Simulación de demostración con fallas (paso 2.2) |
| simulador/generar_escenarios.py | Generación por lotes y carga a MongoDB (paso 2.3) |
| simulador/validar.py | Validación y diagnóstico (paso 2.4) |
