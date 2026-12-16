# Fase 1. Comprensión del negocio

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González
Metodología: CRISP-DM, fase 1

## 1. Contexto del negocio

Trabajamos sobre una plataforma de pagos en línea. Cada vez que un cliente paga, la solicitud pasa por una API, por el servicio de pagos y por la base de datos, y además se consulta a una pasarela externa (el banco) para autorizar la transacción. Si alguna de esas piezas falla o se pone lenta, el cliente no puede pagar, el comercio pierde la venta y la empresa pierde confianza.

Como no tenemos acceso a una plataforma real, construimos un gemelo digital: un simulador que se comporta como ella y genera la misma telemetría que generaría el sistema real (latencias, errores, saturación).

Operaciones que se simulan:

| Operación | Descripción | Peso aproximado en el tráfico |
|---|---|---|
| autorizar_pago | Crear y autorizar un pago con la pasarela del banco | 70 % |
| consultar_estado | Consultar el estado de un pago ya hecho | 25 % |
| reembolso | Devolver un pago al cliente | 5 % |

## 2. Problema que queremos resolver

Hoy la forma más común de enterarse de un problema es una alerta por umbral fijo, por ejemplo "avisar si la latencia p95 pasa de 800 ms". Ese método tiene dos problemas:

- Avisa tarde, porque solo se dispara cuando el daño ya es visible para el cliente.
- Se confunde con los picos normales de demanda (como los días de quincena) y genera falsas alarmas que cansan al equipo.

Queremos comprobar si un modelo de minería de datos, que mira varias variables a la vez y su tendencia, detecta los incidentes antes y con menos falsas alarmas.

**Pregunta del proyecto:** ¿un modelo de minería de datos detecta y anticipa los incidentes del servicio mejor que una alerta tradicional por umbral fijo, medido en recall, falsas alarmas y tiempo de detección?

## 3. Qué es un incidente

**Definición:** un incidente es un periodo de tiempo en el que hay una falla activa en la plataforma que degrada el servicio para los clientes (pagos lentos, rechazados o que no se procesan).

Para el modelo lo llevamos a datos de esta forma:

- La unidad de análisis es una **ventana de 1 minuto**.
- Como las fallas las inyectamos nosotros en el simulador, sabemos exactamente cuándo empiezan y terminan. Eso nos da la "verdad" para etiquetar.
- `incidente_actual = 1` si la ventana cae dentro del intervalo de una falla inyectada.
- `incidente_5min = 1` si una falla comienza en los próximos 5 minutos (es la etiqueta para anticipar).
- Una falla debe durar al menos 3 minutos para contar como incidente; las más cortas se tratan como ruido.

**Qué NO es un incidente:** un pico de demanda normal (quincena, hora pico) que el sistema aguanta sin salirse de sus SLOs. Esto es importante porque es justo lo que confunde al umbral fijo.

## 4. Tipos de falla que se simulan

Para el alcance mínimo se trabajan tres tipos de falla:

| Tipo de falla | Qué pasa en el sistema | Cómo se nota en los datos |
|---|---|---|
| Latencia | La base de datos se pone lenta y el tiempo de servicio sube de forma gradual | Sube latencia_media y latencia_p95; la tendencia de latencia es positiva antes de que se note |
| Errores | La pasarela del banco empieza a fallar y rechaza parte de las solicitudes | Sube tasa_error sin que la latencia cambie mucho |
| Saturación | Se agota el pool de conexiones a la base de datos | Crecen longitud_cola y uso_conexiones_bd, y después sube la latencia |

Además se simulan **picos de demanda normales** (sin falla) para medir cuántas falsas alarmas da cada método.

## 5. Costo de equivocarse

| Error | Qué significa | Impacto |
|---|---|---|
| Falso negativo | Hay un incidente y no se avisa | Los clientes no pueden pagar, se gasta presupuesto de error y el incidente dura más |
| Falsa alarma | Se avisa y no pasa nada | El equipo pierde tiempo y con muchas alarmas empieza a ignorarlas (fatiga de alertas) |

Para una plataforma de pagos consideramos que **un incidente no detectado es más grave que una falsa alarma**, por eso priorizamos el recall, pero sin pasar de un límite de falsas alarmas por día.

## 6. SLIs y SLOs

Estos indicadores definen cuándo el servicio funciona bien. Son valores iniciales que se ajustarán cuando el simulador esté calibrado.

| SLI | Cómo se mide | SLO |
|---|---|---|
| Disponibilidad | Solicitudes sin error de servidor / total de solicitudes | 99,5 % en 30 días simulados |
| Latencia | Percentil 95 del tiempo de respuesta de un pago | ≤ 800 ms en el 99 % de los minutos |
| Éxito de transacciones | Pagos procesados correctamente / pagos válidos recibidos | ≥ 99 % |
| Tiempo de detección (MTTD) | Minutos entre el inicio de la falla y la primera alerta | Menor con el modelo que con el umbral fijo |

**Presupuesto de error:** con un SLO de disponibilidad de 99,5 %, el 0,5 % del tiempo puede fallar. En 30 días son 43.200 minutos, así que el presupuesto es de unos 216 minutos (3,6 horas). Cada minuto que un incidente pasa sin detectarse se descuenta de ahí.

## 7. Línea base: alerta por umbral fijo

Para que la comparación sea justa, la alerta tradicional queda definida así:

- Alerta si **latencia_p95 > 800 ms** o **tasa_error > 2 %**
- durante **2 ventanas seguidas** (para no alertar por un solo minuto raro).

Esta regla se aplica sobre los mismos escenarios de prueba que el modelo.

## 8. Criterios de éxito

| Criterio | Meta | Cómo se mide |
|---|---|---|
| Recall de incidentes | ≥ 85 % | Porcentaje de incidentes que el modelo detecta al menos una vez |
| Precisión | ≥ 70 % | Porcentaje de alertas del modelo que sí correspondían a un incidente |
| Falsas alarmas | ≤ 2 por día simulado | Alertas fuera de cualquier incidente |
| Tiempo de detección | MTTD menor que el del umbral fijo | Minutos desde el inicio de la falla hasta la primera alerta |
| Anticipación | PR-AUC de `incidente_5min` claramente mayor que la proporción de positivos | Curva precisión-recall en el conjunto de prueba |

Estas metas son de referencia y se pueden ajustar con los primeros resultados. El proyecto se considera exitoso si la comparación es rigurosa y está bien explicada, aunque el resultado final no favorezca al modelo.

## 9. Alcance mínimo y mejoras

**Alcance mínimo (obligatorio en las 4 semanas):**
- Un servicio de pagos con las tres operaciones descritas.
- Tres tipos de falla (latencia, errores y saturación) más picos de demanda normales.
- Modelos de detección de anomalías, clasificación y agrupamiento, comparados con el umbral fijo.
- API con login y tablero con SLIs, SLOs y alertas.

**Mejoras (solo si sobra tiempo):**
- Más tipos de falla, como una caída total o una fuga de memoria.
- Varios servicios conectados entre sí.
- Reentrenamiento automático cuando se detecte deriva de datos.

## 10. Supuestos

- El simulador representa de forma razonable el comportamiento de una plataforma de pagos. Para comprobar que el modelo no solo aprende las reglas del simulador, se valida también con un dataset público real.
- Las fallas inyectadas son la verdad para etiquetar los datos.
- Los valores de los SLOs y de la línea base son iniciales y se ajustan en la calibración del simulador (Fase 2).
