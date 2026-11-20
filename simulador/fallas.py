"""Catalogo de fallas del gemelo digital y programacion aleatoria de fallas.

Cada falla tiene:
  - tipo: latencia | errores | saturacion | lentitud_pasarela
  - inicio_s / fin_s: intervalo en que el incidente esta activo (esto se etiqueta)
  - precursor_s: minutos previos con una degradacion leve que todavia no afecta al cliente.
    Algunas fallas no tienen precursor (son abruptas), igual que en la vida real.
  - severidad: que tan fuerte llega a ser la falla en su punto maximo

Intensidad en el tiempo (0 = sin efecto, 1 = maximo):
  precursor: sube de 0 a 0.3 | inicio: sube de 0.3 a 1 en 2 min | meseta: 1
  ultimo minuto: baja a 0 (recuperacion)
"""
import math

# Rango de severidad por tipo (se elige un valor al azar dentro del rango)
CATALOGO = {
    # La BD se pone lenta: el tiempo de consulta se multiplica
    "latencia": {"severidad": (6.0, 14.0), "descripcion": "Base de datos lenta"},
    # La pasarela del banco rechaza una parte de las solicitudes (502)
    "errores": {"severidad": (0.05, 0.25), "descripcion": "Pasarela del banco con errores"},
    # Fuga de conexiones: un proceso toma conexiones del pool y no las devuelve
    "saturacion": {"severidad": (2, 3), "descripcion": "Pool de conexiones de la BD agotado"},
    # El banco responde muy lento y aparecen timeouts (504). Se reserva como tipo "no visto"
    "lentitud_pasarela": {"severidad": (4.0, 10.0), "descripcion": "Pasarela del banco muy lenta"},
}

TIPOS_ENTRENAMIENTO = ["latencia", "errores", "saturacion"]
TIPO_NO_VISTO = "lentitud_pasarela"

RAMPA_S = 120
RECUPERACION_S = 60


def intensidad(falla, t):
    ini, fin, pre = falla["inicio_s"], falla["fin_s"], falla["precursor_s"]
    if t < ini - pre or t >= fin:
        return 0.0
    if t < ini:  # precursor
        return 0.3 * (t - (ini - pre)) / pre
    if t >= fin - RECUPERACION_S:  # recuperacion
        return max(0.0, (fin - t) / RECUPERACION_S)
    if t < ini + RAMPA_S:  # subida
        return 0.3 + 0.7 * (t - ini) / RAMPA_S
    return 1.0


def modificadores(fallas, t, base):
    """Combina el efecto de las fallas activas en el instante t."""
    mod = {"factor_bd": 1.0, "factor_pasarela": 1.0, "prob_error_pasarela": base["prob_error_pasarela"]}
    for f in fallas:
        x = intensidad(f, t)
        if x == 0:
            continue
        if f["tipo"] == "latencia":
            mod["factor_bd"] *= 1 + x * (f["severidad"] - 1)
        elif f["tipo"] == "errores":
            mod["prob_error_pasarela"] += x * f["severidad"]
            mod["factor_pasarela"] *= 1 + 0.3 * x  # el banco tambien se pone un poco mas lento
        elif f["tipo"] == "lentitud_pasarela":
            mod["factor_pasarela"] *= 1 + x * (f["severidad"] - 1)
        # "saturacion" no cambia tiempos: actua con el proceso de fuga de conexiones
    return mod


def conexiones_fugadas(falla, t):
    """Cuantas conexiones del pool tiene tomadas la fuga en el instante t."""
    x = intensidad(falla, t)
    return 0 if x == 0 else math.ceil(x * falla["severidad"])


def programar_fallas(rng, dias, tipos=None, fallas_por_dia=3, dur_min=(5, 40),
                     prob_precursor=0.7, precursor_min=(3, 10), separacion_min=45):
    """Genera una lista aleatoria de fallas sin solapamiento.

    - El numero de fallas por dia sigue una distribucion de Poisson.
    - 70 % de las fallas tienen precursor (degradacion previa); el resto son abruptas.
    """
    tipos = tipos or TIPOS_ENTRENAMIENTO
    fallas = []
    for dia in range(dias):
        n = _poisson(rng, fallas_por_dia)
        candidatos = sorted(rng.uniform(30, 1440 - 60) for _ in range(n))  # minuto del dia
        ultimo_fin = -10_000
        for m in candidatos:
            inicio_min = dia * 1440 + m
            pre = rng.uniform(*precursor_min) if rng.random() < prob_precursor else 0.0
            if inicio_min - pre < ultimo_fin + separacion_min:
                continue
            dur = rng.uniform(*dur_min)
            tipo = rng.choice(tipos)
            lo, hi = CATALOGO[tipo]["severidad"]
            sev = rng.randint(lo, hi) if isinstance(lo, int) else rng.uniform(lo, hi)
            fallas.append({
                "id_falla": len(fallas) + 1,
                "tipo": tipo,
                "inicio_s": round(inicio_min * 60),
                "fin_s": round((inicio_min + dur) * 60),
                "precursor_s": round(pre * 60),
                "severidad": round(sev, 3),
            })
            ultimo_fin = inicio_min + dur
    return fallas


def _poisson(rng, lam):
    # Algoritmo de Knuth (suficiente para lambdas pequenos)
    l, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= l:
            return k
        k += 1
