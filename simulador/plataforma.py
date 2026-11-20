"""Modelo de eventos discretos de la plataforma de pagos (SimPy).

Flujo de una solicitud:
  llega -> espera un worker de la API -> procesa en la app -> pide conexion a la BD
  -> consulta la BD -> (si es pago o reembolso) llama a la pasarela del banco -> responde

Codigos de respuesta:
  200 ok | 402 rechazo del banco (negocio, no es error) | 502 error de la pasarela
  503 sin conexion a la BD a tiempo | 504 la pasarela no respondio a tiempo
"""
import math
import random

import pandas as pd
import simpy

from simulador import fallas as catalogo_fallas
from simulador.config import PARAMS_BASE, SEGUNDOS_DIA


def lognormal(rng, media, cv):
    """Numero aleatorio lognormal con la media y el coeficiente de variacion indicados."""
    sigma = math.sqrt(math.log(1 + cv ** 2))
    mu = math.log(media) - sigma ** 2 / 2
    return rng.lognormvariate(mu, sigma)


class PlataformaPagos:
    def __init__(self, id_simulacion, semilla, dias=1, dia_inicio=1, params=None, fallas=None):
        self.id_simulacion = id_simulacion
        self.semilla = semilla
        self.dias = dias
        self.dia_inicio = dia_inicio
        self.p = {**PARAMS_BASE, **(params or {})}
        self.rng = random.Random(semilla)

        self.env = simpy.Environment()
        self.workers = simpy.Resource(self.env, capacity=self.p["workers_api"])
        self.pool_bd = simpy.Resource(self.env, capacity=self.p["conexiones_bd"])

        # Cada dia tiene una pequena variacion aleatoria de demanda
        v = self.p["variacion_diaria"]
        self.factor_dia = [self.rng.uniform(1 - v, 1 + v) for _ in range(dias)]

        # Fallas programadas (lista de diccionarios, ver simulador/fallas.py)
        self.fallas = fallas or []

        self.solicitudes = []
        self.monitor = []

    # ------------------------------------------------------------------ demanda
    def dia_del_mes(self, t):
        return (self.dia_inicio - 1 + int(t // SEGUNDOS_DIA)) % 30 + 1

    def es_quincena(self, t):
        return self.dia_del_mes(t) in self.p["dias_quincena"]

    def tasa_por_segundo(self, t):
        hora = int((t % SEGUNDOS_DIA) // 3600)
        dia = min(int(t // SEGUNDOS_DIA), self.dias - 1)
        tasa_min = self.p["tasa_pico_por_min"] * self.p["perfil_horario"][hora] * self.factor_dia[dia]
        if self.es_quincena(t):
            tasa_min *= self.p["factor_quincena"]
        return tasa_min / 60

    def elegir_operacion(self):
        ops = self.p["mezcla_operaciones"]
        return self.rng.choices(list(ops), weights=list(ops.values()))[0]

    # ------------------------------------------------------------------ fallas
    def modificadores(self, t):
        """Ajustes que las fallas activas aplican al sistema en el instante t."""
        return catalogo_fallas.modificadores(self.fallas, t, self.p)

    def fuga_conexiones(self, falla):
        """Falla de saturacion: toma conexiones del pool y no las devuelve hasta que termina."""
        yield self.env.timeout(max(0, falla["inicio_s"] - falla["precursor_s"]))
        tomadas = []
        while self.env.now < falla["fin_s"]:
            objetivo = catalogo_fallas.conexiones_fugadas(falla, self.env.now)
            while len(tomadas) < objetivo:
                req = self.pool_bd.request()
                yield req
                tomadas.append(req)
            while len(tomadas) > objetivo:
                self.pool_bd.release(tomadas.pop())
            yield self.env.timeout(10)
        for req in tomadas:
            self.pool_bd.release(req)

    # ------------------------------------------------------------------ procesos
    def generador_llegadas(self):
        while True:
            yield self.env.timeout(self.rng.expovariate(self.tasa_por_segundo(self.env.now)))
            self.env.process(self.atender(self.elegir_operacion()))

    def atender(self, operacion):
        env, p = self.env, self.p
        t_llegada = env.now
        cola_al_llegar = len(self.workers.queue)

        with self.workers.request() as worker:
            # Si la API no puede atender en el tiempo maximo, la solicitud se abandona (503)
            resultado = yield worker | env.timeout(p["espera_max_api_s"])
            if worker not in resultado:
                codigo = 503
            else:
                codigo = yield from self.procesar(operacion)

        self.solicitudes.append(
            (t_llegada, (env.now - t_llegada) * 1000, codigo, operacion, cola_al_llegar)
        )

    def procesar(self, operacion):
        """Trabajo que hace un worker de la API con una solicitud. Devuelve el codigo HTTP."""
        env, p, rng = self.env, self.p, self.rng
        mod = self.modificadores(env.now)
        codigo = 200

        # 1. Logica de la aplicacion
        yield env.timeout(lognormal(rng, p["tiempo_app_ms"][operacion], p["cv_tiempos"]) / 1000)

        # 2. Base de datos: se espera una conexion libre hasta un maximo
        with self.pool_bd.request() as conexion:
            resultado = yield conexion | env.timeout(p["espera_max_bd_s"])
            if conexion not in resultado:
                return 503
            t_bd = lognormal(rng, p["tiempo_bd_ms"][operacion], p["cv_tiempos"]) * mod["factor_bd"]
            yield env.timeout(t_bd / 1000)

        # 3. Pasarela del banco (solo pagos y reembolsos)
        if operacion != "consultar_estado":
            t_pas = lognormal(rng, p["tiempo_pasarela_ms"], p["cv_tiempos"]) * mod["factor_pasarela"] / 1000
            if t_pas > p["timeout_pasarela_s"]:
                yield env.timeout(p["timeout_pasarela_s"])
                return 504
            yield env.timeout(t_pas)
            if rng.random() < mod["prob_error_pasarela"]:
                codigo = 502
            elif operacion == "autorizar_pago" and rng.random() < p["prob_rechazo_negocio"]:
                codigo = 402
        return codigo

    def proceso_monitor(self):
        while True:
            self.monitor.append((
                self.env.now,
                len(self.workers.queue),
                self.pool_bd.count,
                len(self.pool_bd.queue),
            ))
            yield self.env.timeout(self.p["intervalo_monitor_s"])

    # ------------------------------------------------------------------ ejecucion
    def simular(self):
        self.env.process(self.generador_llegadas())
        self.env.process(self.proceso_monitor())
        for falla in self.fallas:
            if falla["tipo"] == "saturacion":
                self.env.process(self.fuga_conexiones(falla))
        self.env.run(until=self.dias * SEGUNDOS_DIA)

        df_sol = pd.DataFrame(
            self.solicitudes,
            columns=["t_llegada", "latencia_ms", "codigo", "operacion", "cola_al_llegar"],
        )
        df_mon = pd.DataFrame(
            self.monitor, columns=["t", "cola_api", "conexiones_en_uso", "cola_bd"]
        )
        return df_sol, df_mon
