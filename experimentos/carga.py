"""Perfil sintético de cuatro facciones, 60 rovers y 40 drones cada una."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from time import perf_counter

from banco import procedencia, resumen_latencia
from equipoA import EquipoA, RADIO
from equipo_base import Percepcion, UnidadVista, distancia_chebyshev
from simulador import BASES_EQUIPO


class ApiSintetica:
    """Transporta envelopes entre vistas del arnés, con cargo energético."""

    def __init__(self, unidad, unidades, bandejas):
        self.unidad = unidad
        self.unidades = unidades
        self.bandejas = bandejas

    def enviar_mensaje(self, dest_id, asunto, datos):
        destino = self.unidades.get(dest_id)
        if not destino or destino.bateria <= 0 or self.unidad.bateria <= 0:
            return False
        self.unidad.bateria = max(0, self.unidad.bateria - .5)
        destino.bateria = max(0, destino.bateria - .5)
        if destino.bateria > 0:
            self.bandejas[dest_id].append({
                "emisor_id": self.unidad.id, "asunto": asunto, "datos": datos,
            })
        return True

    def enviar_cercano(self, rol, asunto, datos, pos):
        candidatos = [
            (distancia_chebyshev(u.pos, pos), u.id) for u in self.unidades.values()
            if u.equipo == self.unidad.equipo and u.tipo == rol and u.bateria > 25
        ]
        if candidatos:
            uid = min(candidatos)[1]
            if self.enviar_mensaje(uid, asunto, datos):
                return uid
        return None

    def enviar_a_recargador_cercano(self, asunto, datos):
        return self.enviar_cercano("dron_recarga", asunto, datos, self.unidad.pos)

    def enviar_a_rover_ocioso_cercano(self, asunto, datos, pos_ref):
        return self.enviar_cercano("rover", asunto, datos, pos_ref)


def flotas(rng):
    unidades = {}
    for letra, (bx, by) in BASES_EQUIPO.items():
        for rol, etiqueta, total in (
            ("rover", "rover", 60),
            ("dron_explorador", "expl", 30),
            ("dron_recarga", "rec", 10),
        ):
            for i in range(total):
                uid = f"{letra}_{etiqueta}_{i}"
                x, y = rng.randrange(4), rng.randrange(4)
                pos = (bx - x if bx else x, by - y if by else y)
                unidades[uid] = UnidadVista(
                    uid, letra, rol, pos, 100.0, 0, 5 if rol == "rover" else 0,
                    "activo", False, int(rol == "dron_recarga"),
                )
    return unidades


def percepcion(unidad, unidades, hielo, tick, mensajes, rng):
    base = BASES_EQUIPO[unidad.equipo]
    radio = RADIO[unidad.tipo]
    visible = lambda pos: distancia_chebyshev(unidad.pos, pos) <= radio
    aliados = []
    rivales = []
    for otra in unidades.values():
        if visible(otra.pos) and otra.bateria > 0:
            lista = aliados if otra.equipo == unidad.equipo else rivales
            lista.append({
                "id": otra.id, "equipo": otra.equipo, "tipo": otra.tipo,
                "pos": otra.pos, "estado": otra.estado, "bateria": otra.bateria,
            })
    amenaza = tick % 60 >= 30
    x, y = unidad.pos
    tormentas = [(x + rng.uniform(2, 9), y + rng.uniform(-4, 4), 5.0)] if amenaza else []
    fase_final = tick >= 280
    cerca = distancia_chebyshev(unidad.pos, base) <= 2
    return Percepcion(
        tick, base, (60, 45), fase_final, max(0, 30 - .12 * (tick - 280)), cerca,
        [(x, y, cant) for (x, y), cant in hielo.items() if visible((x, y))],
        [], aliados, rivales, tormentas, mensajes,
    )


def aplicar(unidad, accion, base, unidades):
    """Mantiene escenarios activos de decisión con acciones representativas."""
    tipo = accion[0]
    if tipo == "mover":
        x, y = unidad.pos
        unidad.pos = (min(59, max(0, x + accion[1])), min(44, max(0, y + accion[2])))
        unidad.bateria = max(0, unidad.bateria - 1)
    elif tipo == "solicitar_recarga":
        unidad.estado = "esperando_recarga"
    elif tipo == "recargar_aliado":
        objetivo = unidades[accion[1]]
        objetivo.bateria = 100
        objetivo.estado = "activo"
        unidad.carga_recarga = 0
    elif tipo == "recargar_en_base":
        unidad.bateria = 100
        unidad.carga_recarga = int(unidad.tipo == "dron_recarga")
    elif tipo == "extraer":
        unidad.carga = min(5, unidad.carga + 1)
    elif tipo == "depositar":
        unidad.carga = 0


def ejecutar(semilla, ticks):
    rng = Random(semilla)
    unidades = flotas(rng)
    iniciales = {uid: u.pos for uid, u in unidades.items()}
    equipos = {letra: EquipoA() for letra in BASES_EQUIPO}
    for letra, equipo in equipos.items():
        equipo.inicializar(letra, BASES_EQUIPO[letra], (60, 45))
    bandejas = defaultdict(list)
    hielo = {
        (rng.randrange(60), rng.randrange(45)): rng.randint(1, 5) for _ in range(260)
    }
    callbacks = {letra: Counter() for letra in equipos}
    inicio = perf_counter()
    for tick in range(1, ticks + 1):
        for unidad in unidades.values():
            if unidad.tipo == "rover" and tick % 2:
                continue
            # Renovación de vistas para sostener los 100 callbacks en ticks pares.
            if unidad.bateria <= 0:
                unidad.bateria = 70
                unidad.estado = "activo"
            mensajes = bandejas.pop(unidad.id, [])
            per = percepcion(unidad, unidades, hielo, tick, mensajes, rng)
            equipo = equipos[unidad.equipo]
            accion = equipo.decidir_unidad(
                unidad, per, ApiSintetica(unidad, unidades, bandejas)
            )
            callbacks[unidad.equipo][tick] += 1
            aplicar(unidad, accion, per.base_pos, unidades)

    return {
        "entorno": procedencia(),
        "arnes_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "modalidad": "vistas_sinteticas_400",
        "semilla": semilla,
        "ticks": ticks,
        "unidades": len(unidades),
        "roles": Counter(unidad.tipo for unidad in unidades.values()),
        "posiciones_iniciales": iniciales,
        "segundos_reales": perf_counter() - inicio,
        "facciones": {
            letra: {
                "latencia": resumen_latencia(equipo.telemetria["latencia_s"].values()),
                "latencias_s": dict(equipo.telemetria["latencia_s"]),
                "callbacks": callbacks[letra],
            }
            for letra, equipo in equipos.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--semilla", type=int, required=True)
    parser.add_argument("--ticks", type=int, default=320)
    parser.add_argument("--salida", type=Path, required=True)
    args = parser.parse_args()
    if args.ticks < 1:
        parser.error("--ticks debe ser positivo")
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    with args.salida.open("x", encoding="utf-8") as archivo:
        datos = ejecutar(args.semilla, args.ticks)
        json.dump(datos, archivo, ensure_ascii=False)
    for letra, info in datos["facciones"].items():
        print(letra, info["latencia"])


if __name__ == "__main__":
    main()
