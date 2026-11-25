"""Genera lineas de log de texto a partir de una simulacion (para el paso 5.4, mineria de texto).

Los servicios reales escriben logs en ingles con un formato parecido a este:
    2026-11-15T10:03:21.512 ERROR gateway upstream bank returned 502 Bad Gateway request_id=8f3a21 bank=banco_2
Cada solicitud y cada medicion del monitor se convierten en lineas segun lo que paso.
Se agregan mensajes de ruido (heartbeats, cache, reintentos) que aparecen en cualquier momento,
para que el texto no sea trivial de clasificar.
"""
import random

import pandas as pd

from simulador.config import SEGUNDOS_DIA

BANCOS = ["banco_1", "banco_2", "banco_3"]
TABLAS = ["payments", "transactions", "refunds", "ledger"]
MOTIVOS = ["insufficient_funds", "card_expired", "do_not_honor", "invalid_cvv"]
RUIDO = [
    ("INFO", "scheduler heartbeat ok node={n}"),
    ("INFO", "cache refresh completed keys={k}"),
    ("WARN", "cache miss ratio above target ratio=0.{k}"),
    ("WARN", "retrying notification webhook attempt={n}"),
    ("INFO", "config reload requested by ops"),
    ("WARN", "jvm garbage collection pause ms={k}"),
    ("ERROR", "api unexpected error processing request request_id={id}"),
]


def _id(rng):
    return f"{rng.getrandbits(24):06x}"


def _hora(base, t):
    return (base + pd.to_timedelta(t, unit="s")).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]


def generar_logs(df_sol, df_mon, plataforma, semilla=0, fecha_base="2026-11-01"):
    rng = random.Random(semilla)
    base = pd.Timestamp(fecha_base) + pd.Timedelta(days=plataforma.dia_inicio - 1)
    p = plataforma.p
    lineas = []
    for r in df_sol.itertuples(index=False):
        t, lat, cod, op = r.t_llegada, r.latencia_ms, r.codigo, r.operacion
        mod = plataforma.modificadores(t)
        if cod == 200:
            if lat > 1500:
                lineas.append((t, "WARN", f"api slow request op={op} latency_ms={lat:.0f} request_id={_id(rng)}"))
            elif rng.random() < 0.01:
                lineas.append((t, "INFO", f"api request completed op={op} status=200 latency_ms={lat:.0f}"))
        elif cod == 402:
            lineas.append((t, "INFO", f"payments payment declined by issuer reason={rng.choice(MOTIVOS)} request_id={_id(rng)}"))
        elif cod == 502:
            if rng.random() < 0.7:
                lineas.append((t, "ERROR", f"gateway upstream bank returned 502 Bad Gateway request_id={_id(rng)} bank={rng.choice(BANCOS)}"))
            else:
                lineas.append((t, "ERROR", f"gateway connection reset by peer host={rng.choice(BANCOS)}.api attempt={rng.randint(1, 3)}"))
        elif cod == 504:
            lineas.append((t, "ERROR", f"gateway timeout after {p['timeout_pasarela_s'] * 1000:.0f} ms waiting for bank response request_id={_id(rng)}"))
        elif cod == 503 and lat >= p["espera_max_api_s"] * 1000 - 50:
            lineas.append((t, "ERROR", f"api request abandoned in worker queue after {lat:.0f} ms queue_len={r.cola_al_llegar}"))
        elif cod == 503:
            lineas.append((t, "ERROR", f"db could not acquire connection from pool within {p['espera_max_bd_s'] * 1000:.0f} ms request_id={_id(rng)}"))
        # La base de datos escribe "slow query" cuando una consulta tarda mucho (no depende del codigo final)
        if op != "consultar_estado" and mod["factor_bd"] > 2 and rng.random() < 0.4:
            dur = p["tiempo_bd_ms"][op] * mod["factor_bd"] * rng.uniform(0.6, 1.6)
            lineas.append((t, "WARN", f"db slow query on table {rng.choice(TABLAS)} duration_ms={dur:.0f}"))
        if mod["factor_pasarela"] > 2 and cod == 200 and rng.random() < 0.3:
            lineas.append((t, "WARN", f"gateway bank response slow bank={rng.choice(BANCOS)} latency_ms={lat:.0f}"))

    cap = p["conexiones_bd"]
    for r in df_mon.itertuples(index=False):
        if r.conexiones_en_uso >= cap - 1 and r.cola_bd > 0:
            lineas.append((r.t, "WARN", f"db connection pool usage high active={r.conexiones_en_uso}/{cap} waiting={r.cola_bd}"))
        if r.cola_api >= 4:
            lineas.append((r.t, "WARN", f"api worker queue backlog size={r.cola_api}"))

    # Ruido de fondo: unas lineas por hora en cualquier momento
    for _ in range(int(plataforma.dias * 24 * 6)):
        t = rng.uniform(0, plataforma.dias * SEGUNDOS_DIA)
        nivel, plantilla = rng.choice(RUIDO)
        lineas.append((t, nivel, plantilla.format(n=rng.randint(1, 9), k=rng.randint(10, 99), id=_id(rng))))

    lineas.sort(key=lambda x: x[0])
    return pd.DataFrame({"t": [l[0] for l in lineas], "minuto": [int(l[0] // 60) for l in lineas],
                         "nivel": [l[1] for l in lineas],
                         "linea": [f"{_hora(base, l[0])} {l[1]} {l[2]}" for l in lineas]})
