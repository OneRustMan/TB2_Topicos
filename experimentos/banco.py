"""Evaluación reproducible del motor original a paso fijo."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
import random
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame

from equipo_base import EquipoBase, distancia_chebyshev
from simulador import BASES_EQUIPO, SimuladorMarte


def resumen_latencia(tiempos):
    """Resume tiempos en segundos por tick y devuelve milisegundos."""
    ordenados = sorted(valor * 1000 for valor in tiempos)
    if not ordenados:
        return {}

    def percentil(proporcion):
        return ordenados[math.ceil(len(ordenados) * proporcion) - 1]

    return {
        "muestras": len(ordenados),
        "media_ms": sum(ordenados) / len(ordenados),
        "p95_ms": percentil(0.95),
        "p99_ms": percentil(0.99),
        "max_ms": ordenados[-1],
    }


class Medidor:
    """Decora las llamadas del evaluado sin devolverle telemetría."""

    def __init__(self, equipo):
        self.equipo = equipo
        self.nombre = equipo.nombre
        self.latencias = defaultdict(float)
        self.cobertura = set()
        self.repetidas = 0
        self.observaciones = 0
        self.destinos = defaultdict(dict)
        self.movimientos = 0
        self.redundantes = 0
        self.redundantes_hacia_veta = 0
        self.destinos_hacia_veta = defaultdict(dict)

    def decidir_unidad(self, unidad, percepcion, api):
        inicio = perf_counter()
        accion = self.equipo.decidir_unidad(unidad, percepcion, api)
        self.latencias[percepcion.tick] += perf_counter() - inicio

        radio = {"rover": 5, "dron_explorador": 9, "dron_recarga": 7}
        alcance = radio[unidad.tipo]
        x, y = unidad.pos
        ancho, alto = percepcion.grid_size
        huella = {
            (px, py)
            for px in range(max(0, x - alcance), min(ancho, x + alcance + 1))
            for py in range(max(0, y - alcance), min(alto, y + alcance + 1))
        }
        antes = len(self.cobertura)
        self.cobertura.update(huella)
        self.observaciones += len(huella)
        self.repetidas += antes + len(huella) - len(self.cobertura)

        if unidad.tipo == "rover" and accion[0] == "mover":
            self.movimientos += 1
            objetivo = self.objetivo_hielo(unidad.id)
            if objetivo is not None:
                destinos = self.destinos[percepcion.tick]
                propietario = destinos.setdefault(tuple(objetivo), unidad.id)
                self.redundantes += propietario != unidad.id
                prox = (x + accion[1], y + accion[2])
                if (
                    unidad.carga < unidad.capacidad and not percepcion.fase_final
                    and distancia_chebyshev(prox, tuple(objetivo))
                    < distancia_chebyshev(unidad.pos, tuple(objetivo))
                ):
                    destinos = self.destinos_hacia_veta[percepcion.tick]
                    propietario = destinos.setdefault(tuple(objetivo), unidad.id)
                    self.redundantes_hacia_veta += propietario != unidad.id
        return accion

    def objetivo_hielo(self, uid):
        if type(self.equipo) is EquipoBase:
            return self.equipo.memoria.get(uid, {}).get("objetivo_hielo")
        return self.equipo.objetivo_para_pruebas(uid)


class MotorMedido(SimuladorMarte):
    """Observa mensajes y efectos reales usando las reglas heredadas."""

    def __init__(self):
        self.mensajes = Counter()
        self.entregas = Counter()
        self.energia_comunicacion = Counter()
        self.recargas = Counter()
        self.bateria_acciones = defaultdict(Counter)
        self.vivos_por_eleccion = defaultdict(dict)
        self.impacto_tormenta = defaultdict(float)
        self.movimiento_por_rol = defaultdict(Counter)
        super().__init__()

    def _tick_logico(self):
        super()._tick_logico()
        for letra, medidor in self.equipos.items():
            datos = getattr(medidor.equipo, "telemetria", {})
            votos = datos.get("votaciones", ())
            if votos and votos[-1]["tick"] == self.tick_count:
                self.vivos_por_eleccion[letra][votos[-1]["ronda"]] = [
                    u.id for u in self.unidades
                    if u.equipo == letra and u.estado != "muerto"
                ]

    def _aplicar_pulso_tormentas(self):
        antes = {
            letra: stats["bateria_usada"] for letra, stats in self.stats_equipo.items()
        }
        super()._aplicar_pulso_tormentas()
        for letra, stats in self.stats_equipo.items():
            self.impacto_tormenta[letra] += stats["bateria_usada"] - antes[letra]

    def enviar_mensaje_unidad(self, emisor, dest_id, asunto, datos):
        destino = self.unidades_por_id.get(dest_id)
        origen_antes = emisor.bateria
        destino_antes = destino.bateria if destino else 0
        entregado = super().enviar_mensaje_unidad(emisor, dest_id, asunto, datos)
        if entregado:
            self.mensajes[emisor.equipo] += 1
            if destino is emisor:
                self.energia_comunicacion[emisor.equipo] += origen_antes - emisor.bateria
            else:
                self.energia_comunicacion[emisor.equipo] += origen_antes - emisor.bateria
                self.energia_comunicacion[destino.equipo] += destino_antes - destino.bateria
            if destino.estado != "muerto":
                self.entregas[destino.equipo] += 1
        return entregado

    def _ejecutar_accion(self, unidad, accion):
        carga_previa = unidad.carga_recarga
        bateria_previa = unidad.bateria
        super()._ejecutar_accion(unidad, accion)
        if accion[0] == "recargar_aliado" and unidad.carga_recarga < carga_previa:
            self.recargas[unidad.equipo] += 1
        if unidad.bateria < bateria_previa:
            gasto = bateria_previa - unidad.bateria
            self.bateria_acciones[unidad.equipo][accion[0]] += gasto
            if accion[0] == "mover":
                self.movimiento_por_rol[unidad.equipo][unidad.tipo] += gasto


def ejecutar(semilla, letra, estrategia, max_ticks, variante="normal"):
    random.seed(semilla)
    motor = MotorMedido()
    iniciales = {unidad.id: unidad.pos for unidad in motor.unidades}
    for clave, base in BASES_EQUIPO.items():
        equipo = EquipoBase()
        if clave == letra and estrategia == "ares":
            from equipoA import EquipoA

            if variante == "sectores_escalonados":
                from patrulla import SectoresEscalonados

                equipo = SectoresEscalonados()
            else:
                equipo = EquipoA()
            equipo.configurar_experimento(variante)
        equipo.inicializar(clave, base, (60, 45))
        motor.equipos[clave] = Medidor(equipo)
    inicio = perf_counter()
    for _ in range(max_ticks * 6 + 1):
        if motor.tick_count >= max_ticks:
            break
        motor.actualizar(0.02)
        if motor.simulacion_terminada:
            break
    ranking = motor.obtener_ranking()
    for puesto, fila in enumerate(ranking, 1):
        clave = fila["letra"]
        medidor = motor.equipos[clave]
        equipo = medidor.equipo
        protocolos = getattr(equipo, "telemetria", None)
        convergencia = []
        if protocolos:
            for votacion in protocolos["votaciones"]:
                ronda = votacion["ronda"]
                vivos = set(motor.vivos_por_eleccion[clave].get(ronda, ()))
                aplicaron = {
                    uid: tick for r, uid, tick, _, politica in protocolos["aplicaciones"]
                    if r == ronda and uid in vivos and politica == votacion["ganadora"]
                }
                convergencia.append({
                    "ronda": ronda,
                    "vivos_al_resultado": len(vivos),
                    "aplicaron": len(aplicaron),
                    "proporcion": len(aplicaron) / len(vivos) if vivos else None,
                    "ticks_hasta_ultimo_receptor": max(aplicaron.values()) - votacion["tick"]
                    if aplicaron else None,
                })
        fila.update(
            posicion=puesto,
            mensajes=motor.mensajes[clave],
            entregas=motor.entregas[clave],
            energia_comunicacion=motor.energia_comunicacion[clave],
            recargas=motor.recargas[clave],
            restos=sum(quien == clave for _, quien in motor.restos_consumidos),
            cobertura=len(medidor.cobertura) / 2700,
            observaciones=medidor.observaciones,
            observaciones_repetidas=medidor.repetidas,
            movimientos_rover_solicitados=medidor.movimientos,
            movimientos_redundantes_estimados=medidor.redundantes,
            movimientos_redundantes_con_avance=medidor.redundantes_hacia_veta,
            bateria_movimiento_por_rol=motor.movimiento_por_rol[clave],
            latencia=resumen_latencia(
                medidor.latencias.get(tick, 0) for tick in range(1, motor.tick_count + 1)
            ),
            latencias_s=dict(medidor.latencias),
            bateria_por_accion=motor.bateria_acciones[clave],
            bateria_pulsos=motor.impacto_tormenta[clave],
            convergencia=convergencia,
            protocolos=protocolos,
        )
    return {
        "modalidad": "motor_original_200",
        "semilla": semilla,
        "letra_evaluada": letra,
        "estrategia": estrategia,
        "variante": variante,
        "unidades": len(iniciales),
        "roles": Counter(unidad.tipo for unidad in motor.unidades),
        "posiciones_iniciales": iniciales,
        "dt": 0.02,
        "limite_ticks": max_ticks,
        "ticks": motor.tick_count,
        "segundos_reales": perf_counter() - inicio,
        "completa": motor.simulacion_terminada,
        "hielo_restante": sum(motor.hielo.values()),
        "ranking": ranking,
    }


def procedencia():
    return {
        "python": platform.python_version(),
        "pygame": pygame.version.ver,
        "plataforma": platform.platform(),
        "cpu": platform.processor() or platform.machine(),
        "git": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "sha256": {
            nombre: sha256((ROOT / nombre).read_bytes()).hexdigest()
            for nombre in (
                "Enunciado.pdf", "simulador.py", "equipo_base.py",
                "equipoA.py", "requirements.txt", "experimentos/banco.py",
                "experimentos/patrulla.py",
            )
            if (ROOT / nombre).is_file()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--semillas", type=int, nargs="+", required=True)
    parser.add_argument("--letras", nargs="+", choices="ABCD", default=["A"])
    parser.add_argument("--estrategia", choices=("base", "ares"), default="base")
    parser.add_argument(
        "--variante",
        choices=(
            "normal", "sin_cnp", "sin_cooldown", "politica_fija",
            "electorado_amplio", "expansion_inicial", "sectores_escalonados",
        ),
        default="normal",
    )
    parser.add_argument("--max-ticks", type=int, default=6000)
    parser.add_argument("--salida", type=Path, required=True)
    args = parser.parse_args()
    if args.max_ticks < 1:
        parser.error("--max-ticks debe ser positivo")
    args.salida.mkdir(parents=True, exist_ok=True)
    origen = procedencia()
    for semilla in args.semillas:
        for letra in args.letras:
            archivo = args.salida / (
                f"{args.estrategia}-{args.variante}-{semilla}-{letra}.json"
            )
            with archivo.open("x", encoding="utf-8") as salida:
                datos = ejecutar(
                    semilla, letra, args.estrategia, args.max_ticks, args.variante
                )
                json.dump({"entorno": origen, **datos}, salida, ensure_ascii=False)
            fila = next(f for f in datos["ranking"] if f["letra"] == letra)
            print(archivo.name, datos["completa"], fila["ratio"], fila["posicion"], flush=True)


if __name__ == "__main__":
    main()
