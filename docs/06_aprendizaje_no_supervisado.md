# Hito 4. Aprendizaje no supervisado: anomalías, PCA, clustering y reglas de asociación

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González
Notebooks: `analisis/06_anomalias.ipynb`, `analisis/07_pca_clustering.ipynb`, `analisis/08_reglas_asociacion.ipynb`

## 1. ¿Por qué métodos no supervisados?

Los modelos del hito 3 aprendieron de fallas etiquetadas, así que solo reconocen lo que se parece a lo que ya vieron. En operación real las etiquetas son escasas y aparecen fallas nuevas. Este hito responde tres preguntas sin usar etiquetas para entrenar:

| Pregunta | Método | Hipótesis |
|---|---|---|
| ¿Se puede detectar una falla sin haberla visto nunca? | Isolation Forest y LOF | H2 |
| ¿Los incidentes se agrupan solos según su causa? | PCA, K-means y clustering jerárquico | H3 |
| ¿Qué combinaciones de síntomas indican un incidente y su causa? | Reglas de asociación (Apriori) | Apoyo al diagnóstico |

## 2. Detección de anomalías (H2)

**Método**
- Los detectores se entrenaron **solo con tráfico normal**: 89.091 minutos de entrenamiento sin incidente y que tampoco eran previos a uno.
- El umbral de alerta se fijó en el **percentil 99,5 de los puntajes normales**, sin mirar las etiquetas, para que el método sea realmente no supervisado.
- La alerta exige 2 minutos seguidos por encima del umbral.

**Resultados con datos simulados**

| Conjunto | Modelo | Fallas detectadas | MTTD (min) | Falsas alarmas/día |
|---|---|---|---|---|
| Prueba | Umbral fijo | 85,7 % | 1,48 | 1,76 |
| Prueba | XGBoost (supervisado) | 100 % | 0,96 | 0,24 |
| Prueba | Isolation Forest | 57,1 % | 2,96 | 0,67 |
| Prueba | **LOF** | **98,0 %** | **−0,04** | **0,29** |
| No visto | Umbral fijo | 88,5 % | 0,96 | 1,25 |
| No visto | XGBoost (supervisado) | 100 % | 0,81 | 0,17 |
| No visto | Isolation Forest | 65,4 % | 2,24 | 0,00 |
| No visto | **LOF** | **100 %** | **−0,46** | **0,00** |

**Resultados con datos reales (NAB, 23 series con anomalías y 48 ventanas)**

| Método | Ventanas detectadas | Falsas alarmas/día |
|---|---|---|
| Regla simple (z > 3 frente a la media de la última hora) | 25,0 % (12 de 48) | 0,16 |
| **Isolation Forest** | **72,9 % (35 de 48)** | 0,79 |

En la serie principal (`ec2_request_latency_system_failure`), Isolation Forest detectó las 3 anomalías y la regla z > 3 ninguna.

**Análisis**
- **H2 se confirma.** LOF, sin haber visto ninguna falla, detecta el 98 % de las fallas de prueba y el 100 % de las de los escenarios no vistos, incluida `lentitud_pasarela`. Su MTTD negativo indica que en promedio avisa **antes** del inicio del incidente, porque nota los precursores. En los datos reales, Isolation Forest detecta casi tres veces más ventanas que la regla simple.
- **No todos los métodos rinden igual.** Isolation Forest es débil en el simulador (solo detecta el 21 % de las fallas de errores del banco), pero fuerte en el NAB. La razón está en cómo funciona: hace cortes al azar sobre una variable a la vez. Con 9 variables, una falla que se nota en una sola (la tasa de error) queda diluida; en las series del NAB, con pocas variables derivadas de una sola métrica, eso no pasa. LOF compara distancias en todas las variables a la vez y no tiene ese problema.
- **Uso práctico.** El modelo supervisado sigue siendo el más preciso para las fallas conocidas. El detector no supervisado funciona como **red de seguridad** para lo desconocido. En el despliegue (hito 7) se usarán los dos.

## 3. PCA

Se aplicó sobre las 7 variables de síntomas por minuto, con logaritmo en la latencia y la cola, y estandarizadas.

| Componente | Varianza explicada | Acumulada | Interpretación (cargas) |
|---|---|---|---|
| PC1 | 69,2 % | 69,2 % | Degradación general: latencia, cola, pool y errores cargan parecido (0,35 – 0,44) |
| PC2 | 13,8 % | 83,0 % | Demanda: casi solo solicitudes por minuto (carga 0,90) |
| PC3 | 8,1 % | 91,1 % | Separa los errores y el pool (+0,47 y +0,53) de la latencia (−0,31 y −0,52) |

Con 3 componentes se conserva el 91 % de la información de 7 variables. La PC2 confirma lo que se vio en el EDA: la demanda es una dimensión aparte de la degradación, y por eso un pico de quincena no debe confundirse con una falla. En la proyección 2D, los minutos normales forman una nube compacta y cada tipo de falla se aleja en una dirección distinta.

## 4. Clustering de incidentes (H3)

**Método**
- Las 289 fallas se describieron con 12 variables de síntomas: máximo, promedio y subida frente a los 5 minutos previos de la latencia p95, la tasa de error, el uso del pool y la cola.
- **No se usaron ni el tipo ni la severidad.**
- k se eligió por el coeficiente de silueta, probando de 2 a 10 grupos.

| k | Silueta | ARI con el tipo (solo referencia) |
|---|---|---|
| 4 | 0,585 | 0,501 |
| 5 | 0,574 | 0,675 |
| **8** | **0,586** | **0,631** |

**Coincidencia de los grupos (k = 8) con el tipo real**

| Método | ARI | NMI | Homogeneidad | Completitud |
|---|---|---|---|---|
| K-means | 0,631 | 0,758 | **0,956** | 0,628 |
| Jerárquico (Ward) | 0,644 | 0,767 | 0,965 | 0,637 |
| K-means forzando k = 4 | 0,501 | 0,651 | 0,667 | 0,636 |

**Composición de los grupos (K-means, k = 8)**

| Grupo | Errores | Latencia | Lentitud pasarela | Saturación |
|---|---|---|---|---|
| 0 | | 26 | | |
| 1 | 86 | | | |
| 2 | | | | 38 |
| 3 | | | | 50 |
| 4 | | | 10 | |
| 5 | | 26 | | |
| 6 | | | | 9 |
| 7 | 1 | 40 | 3 | |

**Análisis**
- **H3 se confirma, con un matiz.** La homogeneidad de 0,956 significa que cada grupo contiene casi un solo tipo de falla: 7 de los 8 grupos son 100 % puros. La completitud de 0,63 significa que un mismo tipo queda repartido en varios grupos.
- **Esa división no es un error: es la severidad.** Por ejemplo, las saturaciones quedan en tres grupos según cuántas conexiones se perdieron. El clustering descubre "tipo × severidad", que es más información de la que se buscaba.
- **La falla no vista forma su propio grupo.** 10 de los 13 casos de `lentitud_pasarela` quedan en el grupo 4, sin que nadie la haya enseñado. Es útil en operación: un grupo nuevo es una señal de que apareció un problema distinto.
- **Forzar k = 4 empeora el resultado:** mezcla errores con latencia. El número natural de grupos lo da la silueta, no el número de etiquetas que uno espera.

## 5. Reglas de asociación (Apriori)

**Método**
- Las variables se convirtieron en síntomas (por ejemplo, "pool BD alto" si supera el percentil 99 del tráfico normal).
- Se buscaron reglas en dos niveles: por minuto (→ incidente o normal) y por incidente completo (→ tipo de falla).
- En el segundo nivel se agregaron síntomas **ausentes**, como "latencia normal", porque Apriori solo trabaja con elementos presentes y para diagnosticar importa también lo que no se ve.

**5.1 ¿Por qué falla el umbral fijo?**

| Minutos con p95 > 800 ms | Cantidad | % que son incidente |
|---|---|---|
| Todos | 2.610 | 69,2 % |
| En día normal | 1.371 | 96,6 % |
| En quincena | 1.239 | **38,7 %** |
| Con demanda alta, sin pool ni errores altos | 647 | **0,2 %** |

Regla con mayor confianza hacia "normal": {demanda alta, hora pico, p95 > 800 ms} → NORMAL, con confianza de 85 %.

**5.2 Reglas que indican incidente:** {cola alta, error alto, pool BD alto} → INCIDENTE, con confianza de 100 % y lift de 25,3. Cuando varios subsistemas se degradan al mismo tiempo, siempre es un incidente.

**5.3 Reglas de diagnóstico**

| Si se observa | Entonces | Soporte | Confianza | Lift |
|---|---|---|---|---|
| Latencia normal y pool BD normal | Errores del banco | 20,8 % | 100 % | 3,3 |
| Cola alta y error bajo | Base de datos lenta | 4,8 % | 88 % | 2,8 |
| Pool BD saturado (> 90 %) | Saturación | 16,3 % | 100 % | 3,0 |
| Aviso previo y pool BD normal | Lentitud de la pasarela | 2,1 % | 100 % | 22,2 |

Estas reglas se pueden copiar tal cual en el runbook del equipo de guardia, y se reutilizan en el recomendador de acciones del hito 6.

## 6. Conclusiones del hito

1. **H2 (anomalías):** confirmada. Un detector entrenado solo con tráfico normal detecta fallas nuevas en datos simulados (LOF: 100 % de los escenarios no vistos) y en datos reales (Isolation Forest: 73 % de las ventanas del NAB frente a 25 % de una regla simple).
2. **H3 (clustering):** confirmada con un matiz. Los grupos son casi puros por tipo de falla (homogeneidad 0,96) y además separan la severidad. La falla no vista forma su propio grupo.
3. **PCA:** el 91 % de la información cabe en 3 componentes, y la demanda resulta ser una dimensión independiente de la degradación.
4. **Reglas de asociación:** explican con datos por qué el umbral fijo da falsas alarmas en quincena y producen reglas de diagnóstico legibles para el runbook.
5. **Para el despliegue:** se combinarán el modelo supervisado (XGBoost), como detector principal; el no supervisado (LOF), como red de seguridad; y las reglas o el clustering, para sugerir la causa probable.
