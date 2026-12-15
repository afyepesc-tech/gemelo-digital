"""Fechas que mueven las ventas y que el dataset no marca como festivo.

El dataset de Kaggle solo marca cuatro festivos (Super Bowl, Labor Day, Accion de Gracias y Navidad).
En el paso V3 el detector de semanas anormales encontro, sobre todo, semanas de Semana Santa y de
Navidad corrida: son fechas moviles que cambian de semana cada anio. Este modulo las calcula para poder
explicar esas alertas.

En el paso V4 se agrega el calendario colombiano para los pequeños negocios: los 18 festivos de la
Ley 51 de 1983, los días de pago de quincena, la prima de servicios de junio y diciembre y los puentes.
"""
from datetime import date, timedelta

import pandas as pd


def pascua(anio):
    """Domingo de Pascua (algoritmo anonimo gregoriano, Meeus/Jones/Butcher)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return date(anio, mes, dia)


def evento_cercano(fecha):
    """Nombre de la fecha especial que cae dentro de la semana que termina en `fecha` (viernes) o en la
    semana siguiente, o None. Sirve para explicar una semana anormal: compras antes de la fecha, o caida
    despues de ella."""
    f = pd.Timestamp(fecha).date()
    inicio = f - timedelta(days=6)
    eventos = {
        "Semana Santa": pascua(f.year),
        "Navidad": date(f.year, 12, 25),
        "Año nuevo": date(f.year, 1, 1),
        "Año nuevo ": date(f.year + 1, 1, 1),
        "Día de la Independencia (EE. UU.)": date(f.year, 7, 4),
        "Memorial Day": _ultimo_lunes(f.year, 5),
    }
    for nombre, dia in eventos.items():
        if inicio - timedelta(days=7) <= dia <= f + timedelta(days=7):
            return nombre.strip()
    return None


def _ultimo_lunes(anio, mes):
    d = date(anio, mes + 1, 1) - timedelta(days=1)
    while d.weekday() != 0:
        d -= timedelta(days=1)
    return d


# ------------------------------------------------------------------ calendario colombiano (paso V4)
# Ley 51 de 1983 ("ley Emiliani"): 18 festivos al año. Unos son fijos, otros se corren al lunes
# siguiente si no caen en lunes, y otros dependen de la Pascua.
FIJOS = {(1, 1): "Año Nuevo", (5, 1): "Día del Trabajo", (7, 20): "Día de la Independencia",
         (8, 7): "Batalla de Boyacá", (12, 8): "Inmaculada Concepción", (12, 25): "Navidad"}
TRASLADABLES = {(1, 6): "Reyes Magos", (3, 19): "San José", (6, 29): "San Pedro y San Pablo",
                (8, 15): "Asunción de la Virgen", (10, 12): "Día de la Raza", (11, 1): "Todos los Santos",
                (11, 11): "Independencia de Cartagena"}
DESDE_PASCUA = {-3: ("Jueves Santo", False), -2: ("Viernes Santo", False), 39: ("Ascensión del Señor", True),
                60: ("Corpus Christi", True), 68: ("Sagrado Corazón", True)}   # (nombre, se corre al lunes)


def _al_lunes(d):
    return d + timedelta(days=(7 - d.weekday()) % 7)


def festivos_colombia(anio):
    """{fecha: nombre} con los 18 festivos de Colombia del año (Ley 51 de 1983).

    Dos festivos pueden caer el mismo lunes (en 2025, San Pedro y el Sagrado Corazón el 30 de junio):
    en ese caso el día lleva los dos nombres y el año queda con 17 fechas distintas."""
    f = {}

    def agregar(d, nombre):
        f[d] = f"{f[d]} y {nombre}" if d in f else nombre

    for (m, d), n in FIJOS.items():
        agregar(date(anio, m, d), n)
    for (m, d), n in TRASLADABLES.items():
        agregar(_al_lunes(date(anio, m, d)), n)
    p = pascua(anio)
    for dias, (nombre, correr) in DESDE_PASCUA.items():
        d = p + timedelta(days=dias)
        agregar(_al_lunes(d) if correr else d, nombre)
    return dict(sorted(f.items()))


def _habil_anterior(d, festivos):
    """Si el día de pago cae en sábado, domingo o festivo, se paga el día hábil anterior."""
    while d.weekday() >= 5 or d in festivos:
        d -= timedelta(days=1)
    return d


def dias_pago(anio, festivos=None):
    """Días de pago de quincena: el 15 y el último día de cada mes, corridos al día hábil anterior.
    Es la costumbre más común en Colombia (salario quincenal); un negocio con otra fecha puede cambiarla."""
    festivos = festivos if festivos is not None else festivos_colombia(anio)
    pagos = []
    for mes in range(1, 13):
        ultimo = (date(anio + (mes == 12), mes % 12 + 1, 1) - timedelta(days=1))
        pagos += [_habil_anterior(date(anio, mes, 15), festivos), _habil_anterior(ultimo, festivos)]
    return pagos


def calendario_colombia(fechas, frecuencia="D"):
    """Variables del calendario colombiano para cada fecha.

    frecuencia "D" (diaria): cada fila es un día.
    frecuencia "W" (semanal): cada fila es una semana que EMPIEZA en la fecha; la semana tiene el efecto si
    alguno de sus 7 días lo tiene.

    Columnas:
      festivo_co      el día (o la semana) tiene un festivo colombiano
      nombre_festivo  nombre del festivo, o ""
      puente          lunes festivo o el fin de semana anterior a él (fin de semana largo)
      pago_quincena   día de pago o los 2 días siguientes (cuando la gente tiene el dinero)
      prima           temporada de prima de servicios: del 20 al 30 de junio y del 14 al 20 de diciembre
                      (la prima se paga a más tardar el 30 de junio y el 20 de diciembre)
      temporada_navidad  del 21 al 31 de diciembre
    """
    fechas = pd.to_datetime(pd.Series(fechas)).dt.date
    anios = range(min(fechas).year - 1, max(fechas).year + 2)
    festivos = {}
    for a in anios:
        festivos.update(festivos_colombia(a))
    pagos = set()
    for a in anios:
        for p in dias_pago(a, festivos):
            pagos.update(p + timedelta(days=k) for k in range(3))
    puentes = set()
    for d in festivos:
        if d.weekday() == 0:
            puentes.update([d, d - timedelta(days=1), d - timedelta(days=2)])

    def dia(d):
        return {"festivo_co": d in festivos, "nombre_festivo": festivos.get(d, ""), "puente": d in puentes,
                "pago_quincena": d in pagos,
                "prima": (d.month == 6 and 20 <= d.day <= 30) or (d.month == 12 and 14 <= d.day <= 20),
                "temporada_navidad": d.month == 12 and d.day >= 21}

    filas = []
    for f in fechas:
        if frecuencia == "W":
            dias = [dia(f + timedelta(days=k)) for k in range(7)]
            fila = {k: any(x[k] for x in dias) for k in dias[0] if k != "nombre_festivo"}
            fila["nombre_festivo"] = ", ".join(x["nombre_festivo"] for x in dias if x["nombre_festivo"])
        else:
            fila = dia(f)
        filas.append(fila)
    out = pd.DataFrame(filas)
    out.insert(0, "fecha", pd.to_datetime(fechas.values))
    return out
