"""Fechas que mueven las ventas y que el dataset no marca como festivo.

El dataset de Kaggle solo marca cuatro festivos (Super Bowl, Labor Day, Accion de Gracias y Navidad).
En el paso V3 el detector de semanas anormales encontro, sobre todo, semanas de Semana Santa y de
Navidad corrida: son fechas moviles que cambian de semana cada anio. Este modulo las calcula para poder
explicar esas alertas. En el paso V4 se amplia con el calendario colombiano.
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
