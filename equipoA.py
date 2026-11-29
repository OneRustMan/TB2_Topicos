"""Ares. Decisiones locales para el simulador oficial de Marte."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from enum import Enum, auto
from heapq import heappop, heappush
from itertools import product
from time import perf_counter

from equipo_base import EquipoBase, Percepcion, UnidadVista, distancia_chebyshev


Pos = tuple[int, int]
ESPERAR = ("esperar",)
PASOS = tuple(paso for paso in product((-1, 0, 1), repeat=2) if any(paso))
RADIO = {"rover": 5, "dron_explorador": 9, "dron_recarga": 7}
BAJA = 25
RESERVA = 6
TTL_HIELO = 120
TTL_RESTOS = 80
POLITICAS = {
    "expansion": ((.55, .22, .08, .15), 4, 32),
    "ahorro": ((.34, .36, .08, .22), 4, 56),
    "supervivencia": ((.18, .24, .36, .22), 4, 48),
    "repliegue": ((.45, .22, .03, .30), 6, 72),
}


class Rover(Enum):
    OCIOSO = auto()
    EXPLORANDO = auto()
    RECOLECTANDO = auto()
    RETORNANDO = auto()
    CONSUMIENDO_CARRONA = auto()
    ESPERANDO_RECARGA = auto()


class Explorador(Enum):
    PATRULLANDO = auto()
    RETORNANDO_BASE = auto()


class Recargador(Enum):
    EN_ESPERA = auto()
    EN_RESCATE = auto()
    RETORNANDO_BASE = auto()


@dataclass(frozen=True)
class Veta:
    cantidad: int
    tick: int


@dataclass(frozen=True)
class Resto:
    pos: Pos
    combustible: int
    tick: int


@dataclass
class Contexto:
    """Creencias y compromisos exclusivos de una unidad."""

    estado: Rover | Explorador | Recargador
    vetas: dict[Pos, Veta] = field(default_factory=dict)
    restos: dict[str, Resto] = field(default_factory=dict)
    restos_agotados: dict[str, int] = field(default_factory=dict)
    tormentas: tuple = ()
    muestras_tormenta: list = field(default_factory=list)
    sectores: tuple[Pos, ...] = ()
    visitas: dict[Pos, int] = field(default_factory=dict)
    objetivo: tuple | None = None
    rescate: tuple[str, Pos] | None = None
    proximo_auxilio: int = 0
    fase: int = 0
    politica: str = "ahorro"
    anterior: Pos | None = None
    costo_celdas: dict[Pos, float] = field(default_factory=dict)
    tick: int = -1
    mensajes_vistos: dict[tuple, int] = field(default_factory=dict)
    reportes: dict[tuple, int] = field(default_factory=dict)
    reservas: dict[tuple, tuple[str, int]] = field(default_factory=dict)
    subastas: dict[str, Subasta] = field(default_factory=dict)
    propuestas: dict[str, tuple[Tarea, int]] = field(default_factory=dict)
    contrato: Contrato | None = None
    auxilio_id: str | None = None
    auxilio_hasta: int = 0
    proximo_reporte: int = 0
    secuencia: int = 0
    presupuesto_mensajes: int = 2
    censo: dict[str, tuple[str, Pos]] = field(default_factory=dict)
    eleccion: Eleccion | None = None
    version_politica: int = -1
    ultima_ronda: int = -1
    difusion: list[str] = field(default_factory=list)
    difusion_fallos: set[str] = field(default_factory=set)


def distancia(origen, objetivo, radio=0):
    return max(0, distancia_chebyshev(origen, objetivo) - radio)


def fresco(edad, ttl):
    return max(0, 1 - edad / ttl)


def indice(uid):
    sufijo = uid.rsplit("_", 1)[-1]
    return int(sufijo) if sufijo.isdecimal() else sum(map(ord, uid))


def riesgo(ctx, pos):
    """Distingue disco de tormenta y su margen móvil."""
    valor = ctx.costo_celdas.get(pos)
    if valor is None:
        x, y = pos
        valor = 0
        for cx, cy, radio in ctx.tormentas:
            cuadrado = (x - cx) ** 2 + (y - cy) ** 2
            if cuadrado <= radio ** 2:
                valor = 1
                break
            if cuadrado <= (radio + 1.6) ** 2:
                valor = .3
        ctx.costo_celdas[pos] = valor
    return valor


def estimar(ctx, origen, objetivo, radio=0):
    pasos = distancia(origen, objetivo, radio)
    if not ctx.tormentas or pasos == 0:
        return pasos, 0
    muestras = min(pasos, 5)
    ox, oy = origen
    dx, dy = objetivo[0] - ox, objetivo[1] - oy
    longitud = distancia_chebyshev(origen, objetivo)
    riesgo_total = sum(
        riesgo(ctx, (round(ox + dx * pasos * i / (longitud * muestras)),
                     round(oy + dy * pasos * i / (longitud * muestras))))
        for i in range(1, muestras + 1)
    )
    return pasos + 4 * riesgo_total, riesgo_total


def paso_seguro(ctx, origen, objetivo, limites, radio=0):
    """Atajo directo y A* de hasta 20 expansiones cerca de peligro."""
    if distancia(origen, objetivo, radio) == 0:
        return ESPERAR
    directo = tuple((b > a) - (b < a) for a, b in zip(origen, objetivo))
    siguiente = (origen[0] + directo[0], origen[1] + directo[1])
    if not ctx.tormentas or (
        riesgo(ctx, origen) == 0 and riesgo(ctx, siguiente) == 0
        and estimar(ctx, origen, objetivo, radio)[1] == 0
    ):
        return ("mover", *directo)

    frontera = [(distancia(origen, objetivo, radio), 0, origen, None)]
    costos = {origen: 0}
    mejor = (float("inf"), directo)
    for _ in range(20):
        if not frontera:
            break
        _, costo, pos, primero = heappop(frontera)
        if costo != costos[pos]:
            continue
        restante = distancia(pos, objetivo, radio)
        if primero is not None:
            calidad = costo + restante * 1.6 + 4 * riesgo(ctx, pos)
            if calidad < mejor[0]:
                mejor = calidad, primero
            if restante == 0:
                return ("mover", *primero)
        riesgo_pos = riesgo(ctx, pos)
        for dx, dy in PASOS:
            prox = pos[0] + dx, pos[1] + dy
            if not (0 <= prox[0] < limites[0] and 0 <= prox[1] < limites[1]):
                continue
            peligro = max(riesgo_pos, riesgo(ctx, prox))
            nuevo = costo + 1 + 6 * peligro + (prox == ctx.anterior) * .7
            if nuevo >= costos.get(prox, float("inf")):
                continue
            costos[prox] = nuevo
            prioridad = nuevo + 1.3 * distancia(prox, objetivo, radio)
            heappush(frontera, (prioridad, nuevo, prox, primero or (dx, dy)))
    if riesgo(ctx, origen) < .3 and riesgo(ctx, (
        origen[0] + mejor[1][0], origen[1] + mejor[1][1]
    )) == 1:
        # Si la búsqueda parcial no encuentra salida, evita entrar al disco.
        seguros = [
            (dx, dy) for dx, dy in PASOS
            if 0 <= origen[0] + dx < limites[0]
            and 0 <= origen[1] + dy < limites[1]
            and riesgo(ctx, (origen[0] + dx, origen[1] + dy)) < 1
        ]
        if not seguros:
            return ESPERAR
        return ("mover", *min(seguros, key=lambda p: (
            distancia((origen[0] + p[0], origen[1] + p[1]), objetivo, radio),
            p,
        )))
    return ("mover", *mejor[1])


def actualizar_creencias(ctx, unidad, per):
    """Reconcilia evidencia positiva y negativa solo dentro de la visión."""
    ctx.tick = per.tick
    ctx.costo_celdas.clear()
    observadas = tuple(per.tormentas_visible)
    anteriores = ctx.muestras_tormenta[-1][1] if ctx.muestras_tormenta else ()
    ctx.tormentas = observadas
    if observadas and anteriores:
        # Usa el desplazamiento reciente únicamente para ampliar el margen.
        previstas = []
        for cx, cy, radio in observadas:
            dx, dy = min(
                ((cx - ax, cy - ay) for ax, ay, _ in anteriores),
                key=lambda delta: delta[0] ** 2 + delta[1] ** 2,
            )
            avance = dx * dx + dy * dy
            if .01 < avance <= 2.25:
                previstas.append((cx + dx, cy + dy, radio - .75))
        ctx.tormentas += tuple(previstas)
    if observadas or ctx.muestras_tormenta:
        ctx.muestras_tormenta.append((per.tick, observadas))
        ctx.muestras_tormenta[:] = [
            muestra for muestra in ctx.muestras_tormenta[-4:]
            if per.tick - muestra[0] <= 8
        ]
    alcance = RADIO[unidad.tipo]
    vistas = {(x, y): cantidad for x, y, cantidad in per.hielo_visible}
    for pos, veta in list(ctx.vetas.items()):
        if per.tick - veta.tick >= TTL_HIELO:
            del ctx.vetas[pos]
        elif distancia(unidad.pos, pos) <= alcance and pos not in vistas:
            if veta.cantidad:
                ctx.vetas[pos] = Veta(0, per.tick)
    for pos, cantidad in vistas.items():
        ctx.vetas[pos] = Veta(cantidad, per.tick)

    restos = {resto["id"]: resto for resto in per.restos_visible}
    for rid, resto in list(ctx.restos.items()):
        if distancia(unidad.pos, resto.pos) <= alcance and rid not in restos:
            ctx.restos_agotados[rid] = per.tick
            del ctx.restos[rid]
        elif per.tick - resto.tick >= TTL_RESTOS:
            del ctx.restos[rid]
    if per.tick % 16 < 2:
        ctx.restos_agotados = {
            rid: tick for rid, tick in ctx.restos_agotados.items()
            if per.tick - tick < TTL_RESTOS
        }
    for rid, dato in restos.items():
        ctx.restos[rid] = Resto(tuple(dato["pos"]), dato["combustible"], per.tick)


def puntos_sector(base, dimensiones, paso):
    """Teselas en coordenadas relativas a la esquina asignada."""
    ancho, alto = dimensiones
    xs = range(paso // 2, ancho, paso)
    ys = range(paso // 2, alto, paso)
    return tuple(
        (
            ancho - 1 - x if base[0] else x,
            alto - 1 - y if base[1] else y,
        )
        for y in ys
        for x in xs
    )


def frente(ctx, unidad, per):
    """Escalona sectores iniciales y reelige según evidencia privada."""
    if not ctx.sectores:
        separacion = 8 if unidad.tipo == "rover" else 11
        ctx.sectores = tuple(sorted(
            puntos_sector(per.base_pos, per.grid_size, separacion),
            key=lambda p: (distancia(p, per.base_pos), p),
        ))
        ctx.fase = indice(unidad.id)
    if not ctx.sectores:
        return per.base_pos

    pos = unidad.pos
    objetivo = ctx.objetivo
    if objetivo and objetivo[0] == "patrulla":
        punto = objetivo[1]
        if distancia(pos, punto) > 2 and per.tick < objetivo[2]:
            return punto
        ctx.visitas[punto] = per.tick

    cercanos = ctx.sectores
    inicio = ctx.fase % min(12, len(cercanos))
    preferido = cercanos[inicio]
    candidatos = [
        punto for punto in cercanos
        if distancia(pos, punto) + distancia(punto, per.base_pos, 2) + BAJA + 2
        < unidad.bateria
    ] or cercanos
    punto = min(
        candidatos,
        key=lambda p: (
            1.1 * distancia(pos, p)
            + .16 * distancia(p, per.base_pos)
            + .38 * distancia(p, preferido)
            + 52 * fresco(per.tick - ctx.visitas.get(p, -400), 290)
            + (12 if distancia(pos, p) <= 2 else 0),
            p,
        ),
    )
    ctx.objetivo = "patrulla", punto, per.tick + 42
    return punto


def disponible(ctx, unidad, per, tipo, clave):
    reserva = ctx.reservas.get((tipo, clave))
    return reserva is None or reserva[1] <= per.tick or reserva[0] == unidad.id


def elegir_tarea(ctx, unidad, per):
    """Evalúa una lista corta de tareas con retorno y uso de combustible."""
    politica = "repliegue" if per.fase_final else ctx.politica
    (w1, w2, w3, w4), _, _ = POLITICAS[politica]
    pos = unidad.pos
    base = per.base_pos
    restante = unidad.capacidad - unidad.carga
    ordenadas = sorted(
        (
            (p, v) for p, v in ctx.vetas.items() if v.cantidad
            and disponible(ctx, unidad, per, "hielo", p)
        ),
        key=lambda dato: (
            distancia(pos, dato[0]) + .45 * distancia(dato[0], base, 2)
            - 2.4 * min(restante, dato[1].cantidad),
            dato[0],
        ),
    )[:4]

    ganador = None
    mejor = -.08
    competidores = [
        (a["id"], tuple(a["pos"])) for a in per.aliados_visible
        if a["tipo"] == "rover" and a["id"] != unidad.id
        and a["estado"] == "activo" and a["bateria"] > BAJA + 5
    ]
    for punto, veta in ordenadas:
        ida, riesgo_ida = estimar(ctx, pos, punto)
        vuelta, riesgo_vuelta = estimar(ctx, punto, base, 2)
        if unidad.bateria - ida - vuelta < BAJA + RESERVA:
            continue
        cantidad = min(restante, veta.cantidad) * fresco(per.tick - veta.tick, TTL_HIELO)
        ganancia = (cantidad + .48 * unidad.carga) / unidad.capacidad
        costo = min(1, (ida + vuelta) / 68)
        amenaza = min(1, (riesgo_ida + riesgo_vuelta) / 6)
        valor = w1 * ganancia - w2 * costo - w4 * amenaza
        if punto == pos:
            valor += .17
        else:
            ocupado = any(
                distancia(lugar, punto) == 0
                or (distancia(lugar, punto), uid) < (distancia(pos, punto), unidad.id)
                for uid, lugar in competidores
            )
            if ocupado:
                valor -= .11
        if ctx.objetivo and ctx.objetivo[:2] == ("hielo", punto):
            valor += .04
        if valor > mejor:
            ganador, mejor = ("hielo", punto), valor

    aliados = [
        aliado for aliado in per.aliados_visible
        if aliado["id"] != unidad.id and aliado["bateria"] <= 28
        and distancia(pos, tuple(aliado["pos"])) <= 3
    ]
    for rid, resto in sorted(
        ctx.restos.items(), key=lambda item: distancia(pos, item[1].pos)
    )[:6]:
        if not disponible(ctx, unidad, per, "restos", rid):
            continue
        ida, riesgo_ida = estimar(ctx, pos, resto.pos, 1)
        if unidad.bateria - ida <= BAJA or ida > 8:
            continue
        propia = min(100 - unidad.bateria, resto.combustible)
        modo = "propia"
        rendimiento = propia
        if aliados and ida == 0:
            aliado = min(aliados, key=lambda dato: (dato["bateria"], dato["id"]))
            valor_aliado = min(100 - aliado["bateria"], resto.combustible)
            if valor_aliado * .85 > propia or (
                aliado["estado"] == "esperando_recarga"
                and aliado["bateria"] + valor_aliado > BAJA
                and unidad.bateria > 55
            ):
                modo = "transferir", aliado["id"]
                rendimiento = valor_aliado * .85
        valor = (
            w3 * rendimiento / 20 - w2 * min(1, ida / 18)
            - w4 * min(1, riesgo_ida / 4) - .025 * unidad.carga
        )
        if valor > max(0, mejor) and rendimiento >= 6:
            ganador, mejor = ("restos", resto.pos, rid, modo), valor
    return ganador


@dataclass(frozen=True)
class Tarea:
    tipo: str
    clave: str | Pos
    pos: Pos
    valor: int

    def paquete(self):
        return {"tipo": self.tipo, "clave": self.clave, "pos": self.pos, "valor": self.valor}

    @classmethod
    def leer(cls, datos):
        tipo = datos["tipo"]
        clave = tuple(datos["clave"]) if tipo == "hielo" else datos["clave"]
        return cls(tipo, clave, tuple(datos["pos"]), int(datos["valor"]))


@dataclass
class Subasta:
    tarea: Tarea
    candidatos: tuple[str, ...]
    cierre: int
    vence: int
    pujas: dict[str, tuple] = field(default_factory=dict)
    ganador: str | None = None


@dataclass
class Contrato:
    conversacion: str
    gestor: str
    tarea: Tarea
    vence: int
    iniciado: bool = False
    carga_inicial: int | None = None
    bateria_inicial: float | None = None


PERFORMATIVAS = frozenset({
    "REQUEST", "INFORM", "CFP", "PROPOSE", "ACCEPT_PROPOSAL",
    "REJECT_PROPOSAL", "AGREE", "FAILURE",
})


def sobre(unidad, performativa, cid, ontologia, contenido):
    return {
        "performative": performativa, "sender": unidad.id,
        "conversation_id": cid, "ontology": ontologia, "content": contenido,
    }


def pujar(ctx, unidad, per, tarea):
    """Devuelve valor, costo y margen para desempatar de forma reproducible."""
    if unidad.estado == "consumiendo" or unidad.bateria <= BAJA:
        return None
    if tarea.tipo == "rescate":
        if unidad.tipo != "dron_recarga" or not unidad.carga_recarga:
            return None
        if ctx.estado == Recargador.RETORNANDO_BASE and not per.base_aliada_cerca:
            return None
        capacidad = unidad.carga_recarga
    else:
        if unidad.tipo != "rover" or unidad.estado != "activo":
            return None
        capacidad = unidad.capacidad - unidad.carga
        if tarea.tipo == "hielo" and not capacidad:
            return None
        if tarea.tipo == "restos" and unidad.bateria >= 95:
            return None

    ida, riesgo_ida = estimar(ctx, unidad.pos, tarea.pos, int(tarea.tipo != "hielo"))
    vuelta, riesgo_vuelta = estimar(ctx, tarea.pos, per.base_pos, 2)
    margen = unidad.bateria - ida - vuelta - BAJA
    if margen < RESERVA or (tarea.tipo == "restos" and ida > 8):
        return None

    if tarea.tipo == "hielo":
        valor = min(capacidad, tarea.valor) / 5
    elif tarea.tipo == "restos":
        valor = min(tarea.valor, 100 - unidad.bateria) / 20
        capacidad = 5
    else:
        valor = .65 + .35 * (25 - min(25, tarea.valor)) / 25
        capacidad *= 5
    costo = ida + vuelta
    puntuacion = (
        .35 * valor - .25 * min(1, costo / 40)
        - .15 * min(1, (riesgo_ida + riesgo_vuelta) / 6)
        + .15 * min(1, margen / 65) + .10 * capacidad / 5
    )
    return puntuacion, costo, margen


ORDEN_POLITICAS = ("ahorro", "expansion", "supervivencia", "repliegue")
PERIODO_VOTO = 240


def preferencias(ctx, unidad, per):
    """Clasifica políticas a partir de señales locales, con un orden total."""
    ricas = sum(
        cantidad >= 4 and distancia(unidad.pos, (x, y)) <= 12
        for x, y, cantidad in per.hielo_visible
    )
    riesgo_local = min(1, riesgo(ctx, unidad.pos) + .25 * len(ctx.tormentas))
    criticos = sum(a["bateria"] <= BAJA for a in per.aliados_visible)
    escasez = 1 if not per.hielo_visible and per.tick > 400 else 0
    puntuaciones = {
        "expansion": .35 + .13 * min(5, ricas) - .45 * riesgo_local,
        "ahorro": .58 + .27 * riesgo_local,
        "supervivencia": .26 + .16 * min(4, len(per.restos_visible))
        + .10 * min(4, criticos) + .4 * (unidad.bateria <= 35),
        "repliegue": 2 if per.fase_final else .2 + .48 * escasez + .13 * riesgo_local,
    }
    return tuple(sorted(ORDEN_POLITICAS, key=lambda p: -puntuaciones[p]))


def copeland(votos, anterior):
    """Agrega órdenes completos, conserva política anterior en empates."""
    posiciones = [{p: i for i, p in enumerate(voto)} for voto in votos]
    matriz = {
        p: {
            q: sum(v[p] < v[q] for v in posiciones)
            for q in ORDEN_POLITICAS if p != q
        }
        for p in ORDEN_POLITICAS
    }
    puntos = {}
    for p, fila in matriz.items():
        puntos[p] = sum(
            (conteo > matriz[q][p]) - (conteo < matriz[q][p])
            for q, conteo in fila.items()
        )
    ganador = max(
        ORDEN_POLITICAS, key=lambda p: (puntos[p], p == anterior, -ORDEN_POLITICAS.index(p))
    )
    return ganador, matriz, puntos


@dataclass
class Eleccion:
    ronda: int
    cierre: int
    pendientes: list[str]
    invitados: set[str] = field(default_factory=set)
    votos: dict[str, tuple[str, ...]] = field(default_factory=dict)


class EquipoA(EquipoBase):
    """Facción Ares, adaptable a cualquiera de las cuatro esquinas."""

    nombre = "Ares"

    def __init__(self):
        super().__init__()
        self.contextos: dict[str, Contexto] = {}
        self.telemetria = {
            "latencia_s": defaultdict(float), "eventos": Counter(),
            "votaciones": [], "aplicaciones": [], "contratos": [],
        }
        self.variante = "normal"

    def configurar_experimento(self, variante):
        """Configura ablaciones desde el arnés externo."""
        self.variante = variante

    def inicializar(self, letra: str, base_pos: Pos, grid_size: Pos) -> None:
        super().inicializar(letra, base_pos, grid_size)
        self.contextos.clear()
        self.telemetria = {
            "latencia_s": defaultdict(float), "eventos": Counter(),
            "votaciones": [], "aplicaciones": [], "contratos": [],
        }

    def objetivo_para_pruebas(self, uid):
        contexto = self.contextos.get(uid)
        if contexto and contexto.objetivo and contexto.objetivo[0] == "hielo":
            return contexto.objetivo[1]
        return None

    def decidir_unidad(self, unidad: UnidadVista, per: Percepcion, api) -> tuple:
        inicio = perf_counter()
        try:
            if unidad.estado == "muerto":
                return ESPERAR
            ctx = self.contextos.get(unidad.id)
            if ctx is None:
                estado = {
                    "rover": Rover.OCIOSO,
                    "dron_explorador": Explorador.PATRULLANDO,
                    "dron_recarga": Recargador.EN_ESPERA,
                }[unidad.tipo]
                politica = "expansion" if self.variante == "expansion_inicial" else "ahorro"
                ctx = self.contextos[unidad.id] = Contexto(estado, politica=politica)
            previo = ctx.estado
            actualizar_creencias(ctx, unidad, per)
            self.coordinacion(ctx, unidad, per, api)
            if unidad.tipo == "rover":
                accion = self.rover(ctx, unidad, per, api)
            elif unidad.tipo == "dron_explorador":
                accion = self.explorador(ctx, unidad, per)
            else:
                accion = self.recargador(ctx, unidad, per)
            if previo != ctx.estado:
                self.telemetria["eventos"][f"{previo.name}->{ctx.estado.name}"] += 1
            ctx.anterior = unidad.pos
            return accion
        finally:
            self.telemetria["latencia_s"][per.tick] += perf_counter() - inicio

    def enviar(self, ctx, unidad, api, dest, acto, cid, ontologia, datos, urgente=False):
        if dest == unidad.id or not dest.startswith(unidad.equipo + "_"):
            return False
        if ctx.presupuesto_mensajes <= 0 or unidad.bateria <= (1 if urgente else 28):
            return False
        ctx.presupuesto_mensajes -= 1
        ok = api.enviar_mensaje(dest, ontologia, sobre(unidad, acto, cid, ontologia, datos))
        self.telemetria["eventos"][f"{acto}:{ontologia}:{'envio' if ok else 'fallo_envio'}"] += 1
        return ok

    def conversacion(self, ctx, unidad, per):
        ctx.secuencia += 1
        return f"{unidad.id}:{per.tick}:{ctx.secuencia}"

    def coordinacion(self, ctx, unidad, per, api):
        ctx.presupuesto_mensajes = 4
        if per.tick % 16 < 2:
            ctx.mensajes_vistos = {
                k: vence for k, vence in ctx.mensajes_vistos.items() if vence > per.tick
            }
            ctx.reportes = {
                k: tick for k, tick in ctx.reportes.items() if per.tick - tick < 160
            }
            ctx.reservas = {
                k: dato for k, dato in ctx.reservas.items() if dato[1] > per.tick
            }
        ctx.propuestas = {
            cid: dato for cid, dato in ctx.propuestas.items() if dato[1] > per.tick
        }
        for mensaje in per.mensajes:
            datos = mensaje.get("datos", {})
            if not isinstance(datos, dict):
                continue
            acto = datos.get("performative")
            sender = datos.get("sender")
            cid = datos.get("conversation_id")
            ontologia = datos.get("ontology")
            content = datos.get("content")
            if (
                not isinstance(acto, str) or acto not in PERFORMATIVAS
                or not isinstance(sender, str) or sender != mensaje.get("emisor_id")
                or not sender.startswith(unidad.equipo + "_")
                or not isinstance(cid, str) or not isinstance(content, dict)
            ):
                continue
            sello = cid, acto, sender
            if sello in ctx.mensajes_vistos:
                continue
            ctx.mensajes_vistos[sello] = per.tick + 150
            try:
                if ontologia == "hallazgo" and acto == "INFORM":
                    self.recibir_hallazgo(ctx, unidad, per, content, sender)
                elif ontologia == "auxilio":
                    self.recibir_auxilio(ctx, unidad, per, api, acto, sender, cid, content)
                elif ontologia == "contrato":
                    self.recibir_contrato(ctx, unidad, per, api, acto, sender, cid, content)
                elif ontologia == "politica":
                    self.recibir_politica(ctx, unidad, per, api, acto, sender, cid, content)
            except (KeyError, TypeError, ValueError):
                self.telemetria["eventos"]["acl_invalido"] += 1

        self.adjudicar(ctx, unidad, per, api)
        self.verificar_contrato(ctx, unidad, per, api)
        if not per.fase_final and unidad.tipo.startswith("dron") and unidad.bateria > 40:
            self.reportar(ctx, unidad, per, api)
        self.gobernanza(ctx, unidad, per, api)

    def recibir_hallazgo(self, ctx, unidad, per, contenido, sender):
        tarea = Tarea.leer(contenido)
        tick = int(contenido["tick"])
        if not 0 <= per.tick - tick < TTL_RESTOS:
            return
        if not all(0 <= p < d for p, d in zip(tarea.pos, per.grid_size, strict=True)):
            return
        if "reservado" in contenido:
            propietario = contenido["reservado"]
            plazo = min(per.tick + 100, int(contenido["vence"]))
            ctx.reservas[tarea.tipo, tarea.clave] = (propietario, plazo)
        visible = distancia(unidad.pos, tarea.pos) <= RADIO[unidad.tipo]
        if tarea.tipo == "hielo":
            previo = ctx.vetas.get(tarea.pos)
            if (not visible or tarea.valor == 0) and (previo is None or previo.tick < tick):
                ctx.vetas[tarea.pos] = Veta(max(0, min(5, tarea.valor)), tick)
        elif tarea.tipo == "restos" and not visible:
            if ctx.restos_agotados.get(tarea.clave, -1) >= tick:
                return
            previo = ctx.restos.get(tarea.clave)
            if previo is None or previo.tick < tick:
                ctx.restos[tarea.clave] = Resto(tarea.pos, tarea.valor, tick)

    def auxilio(self, ctx, unidad, per, api):
        if max(ctx.proximo_auxilio, ctx.auxilio_hasta) > per.tick or unidad.bateria <= 1:
            return
        ctx.proximo_auxilio = per.tick + 40
        cid = self.conversacion(ctx, unidad, per)
        ctx.auxilio_id = cid
        tarea = Tarea("rescate", unidad.id, unidad.pos, int(unidad.bateria))
        datos = sobre(unidad, "REQUEST", cid, "auxilio", tarea.paquete())
        if api.enviar_a_recargador_cercano("auxilio", datos):
            self.telemetria["eventos"]["REQUEST:auxilio:envio"] += 1

    def recibir_auxilio(self, ctx, unidad, per, api, acto, sender, cid, content):
        if acto == "REQUEST" and unidad.tipo == "dron_recarga":
            tarea = Tarea.leer(content)
            if tarea.tipo != "rescate" or tarea.clave != sender:
                return
            candidatos = self.candidatos(unidad, per, tarea)
            if self.variante == "sin_cnp":
                if ctx.rescate is None and pujar(ctx, unidad, per, tarea) is not None:
                    ctx.rescate = tarea.clave, tarea.pos
                    candidatos = (unidad.id,)
                else:
                    candidatos = ()
            elif candidatos:
                if (
                    unidad.id in candidatos and ctx.contrato is None and not ctx.subastas
                    and distancia(unidad.pos, tarea.pos, 1) <= 7
                    and pujar(ctx, unidad, per, tarea) is not None
                ):
                    candidatos = (unidad.id,)
                candidatos = self.abrir(ctx, unidad, per, api, tarea, candidatos, cid)
            respuesta = "AGREE" if candidatos else "FAILURE"
            self.enviar(ctx, unidad, api, sender, respuesta, cid, "auxilio", {})
        elif cid == ctx.auxilio_id and unidad.tipo == "rover":
            if acto == "AGREE":
                ctx.auxilio_hasta = per.tick + 60
            elif acto == "FAILURE":
                ctx.auxilio_hasta = per.tick + 8

    def candidatos(self, unidad, per, tarea):
        rol = "dron_recarga" if tarea.tipo == "rescate" else "rover"
        lista = [
            (distancia(tuple(al["pos"]), tarea.pos), al["id"])
            for al in per.aliados_visible
            if al["tipo"] == rol and al["estado"] == "activo" and al["bateria"] > 32
            and al["id"] != unidad.id
        ]
        if rol == unidad.tipo:
            lista.append((distancia(unidad.pos, tarea.pos), unidad.id))
        return tuple(uid for _, uid in sorted(lista)[:2])

    def reportar(self, ctx, unidad, per, api):
        if per.tick < ctx.proximo_reporte or per.tick % 4 != indice(unidad.id) % 4:
            return
        ctx.proximo_reporte = per.tick + (4 if self.variante == "sin_cooldown" else 20)
        if unidad.tipo == "dron_recarga" and ctx.estado == Recargador.EN_ESPERA:
            return
        _, minimo, cooldown = POLITICAS[ctx.politica]
        if self.variante == "sin_cooldown":
            cooldown = 0
        tareas = [
            Tarea("hielo", (x, y), (x, y), cantidad)
            for x, y, cantidad in per.hielo_visible if cantidad >= minimo
        ]
        tareas.extend(
            Tarea("restos", r["id"], tuple(r["pos"]), r["combustible"])
            for r in per.restos_visible
        )
        for tarea in sorted(
            tareas, key=lambda t: (
                distancia(t.pos, per.base_pos, 2) - 2 * min(t.valor, 5),
                t.tipo, t.pos,
            )
        )[:6]:
            clave = tarea.tipo, tarea.clave
            if per.tick - ctx.reportes.get(clave, -999) < cooldown:
                continue
            if clave in ctx.reservas and ctx.reservas[clave][1] > per.tick:
                continue
            if any(s.tarea == tarea for s in ctx.subastas.values()):
                continue
            competidores = [
                (distancia(tuple(a["pos"]), tarea.pos), a["id"])
                for a in per.aliados_visible if a["tipo"] == "dron_explorador"
                and a["bateria"] > 40
            ]
            if unidad.tipo == "dron_explorador" and competidores and min(competidores) < (
                distancia(unidad.pos, tarea.pos), unidad.id
            ):
                continue
            candidatos = self.candidatos(unidad, per, tarea)
            contenido = {**tarea.paquete(), "tick": per.tick}
            cid = self.conversacion(ctx, unidad, per)
            if tarea.tipo == "hielo" and any(
                al["tipo"] == "rover" and al["estado"] == "activo"
                and tuple(al["pos"]) == tarea.pos for al in per.aliados_visible
            ):
                ctx.reportes[clave] = per.tick
                continue
            if not candidatos:
                if distancia(tarea.pos, per.base_pos, 2) > 28:
                    continue
                if api.enviar_a_rover_ocioso_cercano(
                    "hallazgo", sobre(unidad, "INFORM", cid, "hallazgo", contenido),
                    pos_ref=tarea.pos,
                ):
                    self.telemetria["eventos"]["INFORM:hallazgo:envio"] += 1
                    ctx.reportes[clave] = per.tick
                    break
                continue
            trayecto_minimo = min(
                distancia(tuple(al["pos"]), tarea.pos)
                for al in per.aliados_visible if al["id"] in candidatos
            )
            conviene_subastar = (
                self.variante != "sin_cnp"
                and (tarea.tipo == "restos" or trayecto_minimo >= 4)
            )
            if not conviene_subastar or not self.abrir(
                ctx, unidad, per, api, tarea, candidatos, cid
            ):
                self.enviar(ctx, unidad, api, candidatos[0], "INFORM", cid, "hallazgo", contenido)
            ctx.reportes[clave] = per.tick
            break

    def abrir(self, ctx, unidad, per, api, tarea, candidatos, cid):
        if len(ctx.subastas) >= 3:
            return ()
        if any(s.tarea.clave == tarea.clave for s in ctx.subastas.values()):
            return ()
        cierre = per.tick + (4 if tarea.tipo == "rescate" else 8)
        vence = cierre + min(100, max(24, 3 * distancia(unidad.pos, tarea.pos) + 30))
        aceptados = []
        propias = {}
        for candidato in candidatos:
            if candidato == unidad.id:
                puja = pujar(ctx, unidad, per, tarea) if ctx.contrato is None else None
                if puja is not None:
                    propias[candidato] = puja
                    aceptados.append(candidato)
            elif self.enviar(ctx, unidad, api, candidato, "CFP", cid, "contrato", {
                "tarea": tarea.paquete(), "cierre": cierre, "vence": vence,
            }):
                aceptados.append(candidato)
        if aceptados:
            ctx.subastas[cid] = Subasta(tarea, tuple(aceptados), cierre, vence, propias)
            self.telemetria["eventos"][f"subastas:{tarea.tipo}:inicio"] += 1
        return tuple(aceptados)

    def recibir_contrato(self, ctx, unidad, per, api, acto, sender, cid, datos):
        if acto == "CFP":
            tarea = Tarea.leer(datos["tarea"])
            if tarea.tipo in {"hielo", "restos"}:
                self.recibir_hallazgo(
                    ctx, unidad, per, {**tarea.paquete(), "tick": per.tick}, sender
                )
            if per.tick > datos["cierre"] or ctx.contrato is not None:
                return
            if len(ctx.propuestas) >= 2 or (per.fase_final and tarea.tipo != "rescate"):
                return
            pendiente = ctx.reservas.get((tarea.tipo, tarea.clave))
            if pendiente and pendiente[1] > per.tick and pendiente[0] != unidad.id:
                return
            puja = pujar(ctx, unidad, per, tarea)
            if puja is not None and self.enviar(
                ctx, unidad, api, sender, "PROPOSE", cid, "contrato", {"puja": puja}
            ):
                ctx.propuestas[cid] = (tarea, int(datos["vence"]))
        elif acto == "PROPOSE":
            subasta = ctx.subastas.get(cid)
            if subasta and per.tick <= subasta.cierre and sender in subasta.candidatos:
                puja = tuple(float(dato) for dato in datos["puja"])
                if len(puja) == 3:
                    subasta.pujas[sender] = puja
        elif acto == "ACCEPT_PROPOSAL":
            propuesta = ctx.propuestas.pop(cid, None)
            if propuesta and not ctx.contrato and per.tick < propuesta[1] and pujar(
                ctx, unidad, per, propuesta[0]
            ) is not None:
                self.comprometer(ctx, cid, sender, *propuesta)
                self.enviar(ctx, unidad, api, sender, "AGREE", cid, "contrato", {})
            else:
                self.enviar(ctx, unidad, api, sender, "FAILURE", cid, "contrato", {}, True)
        elif acto == "REJECT_PROPOSAL":
            ctx.propuestas.pop(cid, None)
            if "tarea" in datos:
                tarea = Tarea.leer(datos["tarea"])
                ctx.reservas[tarea.tipo, tarea.clave] = (datos["ganador"], datos["vence"])
        elif acto in {"INFORM", "FAILURE"}:
            subasta = ctx.subastas.get(cid)
            if subasta and subasta.ganador == sender:
                if acto == "INFORM" and "hallazgo" in datos:
                    self.recibir_hallazgo(ctx, unidad, per, datos["hallazgo"], sender)
                self.cerrar_subasta(ctx, cid, acto == "INFORM")

    def adjudicar(self, ctx, unidad, per, api):
        for cid, subasta in tuple(ctx.subastas.items()):
            tarea = subasta.tarea
            if per.tick >= subasta.vence:
                self.cerrar_subasta(ctx, cid, False)
                if tarea.tipo == "rescate":
                    self.enviar(
                        ctx, unidad, api, tarea.clave, "FAILURE", cid, "auxilio", {}, True
                    )
                continue
            if subasta.ganador is not None:
                continue
            if per.tick < subasta.cierre and len(subasta.pujas) < len(subasta.candidatos):
                continue
            posibles = sorted(subasta.pujas, key=lambda candidato: (
                -subasta.pujas[candidato][0], subasta.pujas[candidato][1],
                -subasta.pujas[candidato][2], candidato,
            ))
            for candidato in posibles:
                if candidato == unidad.id:
                    if ctx.contrato or pujar(ctx, unidad, per, tarea) is None:
                        continue
                    self.comprometer(ctx, cid, unidad.id, tarea, subasta.vence)
                elif not self.enviar(
                    ctx, unidad, api, candidato, "ACCEPT_PROPOSAL", cid, "contrato", {},
                    tarea.tipo == "rescate",
                ):
                    continue
                subasta.ganador = candidato
                ctx.reservas[tarea.tipo, tarea.clave] = (candidato, subasta.vence)
                self.telemetria["eventos"][f"subastas:{tarea.tipo}:adjudicada"] += 1
                break
            if subasta.ganador is None:
                self.cerrar_subasta(ctx, cid, False)
                if tarea.tipo == "rescate":
                    self.enviar(
                        ctx, unidad, api, tarea.clave, "FAILURE", cid, "auxilio", {}, True
                    )
                continue
            for candidato in subasta.pujas:
                if candidato != subasta.ganador:
                    self.enviar(ctx, unidad, api, candidato, "REJECT_PROPOSAL", cid, "contrato", {
                        "tarea": tarea.paquete(), "ganador": subasta.ganador,
                        "vence": subasta.vence,
                    })

    def cerrar_subasta(self, ctx, cid, exito):
        subasta = ctx.subastas.pop(cid, None)
        if subasta is not None:
            tarea = subasta.tarea
            reserva = ctx.reservas.get((tarea.tipo, tarea.clave))
            if reserva == (subasta.ganador, subasta.vence):
                ctx.reservas.pop((tarea.tipo, tarea.clave), None)
            resultado = "completada" if exito else "fallida"
            self.telemetria["eventos"][f"subastas:{tarea.tipo}:{resultado}"] += 1
        self.telemetria["contratos"].append({
            "id": cid, "tick": ctx.tick, "tarea": tarea.paquete(),
            "candidates": subasta.candidatos, "pujas": subasta.pujas,
            "ganador": subasta.ganador, "resultado": resultado,
        })

    def comprometer(self, ctx, cid, gestor, tarea, vence):
        ctx.contrato = Contrato(cid, gestor, tarea, vence)
        if tarea.tipo == "rescate":
            ctx.rescate = tarea.clave, tarea.pos

    def verificar_contrato(self, ctx, unidad, per, api):
        contrato = ctx.contrato
        if contrato is None:
            return
        tarea = contrato.tarea
        completo = agotado = False
        terminado = per.tick >= contrato.vence or unidad.bateria <= BAJA
        if tarea.tipo == "rescate":
            completo = contrato.iniciado and not unidad.carga_recarga
            terminado |= ctx.rescate is None
        else:
            if distancia(unidad.pos, tarea.pos) <= RADIO["rover"]:
                if tarea.tipo == "hielo":
                    agotado = not any((x, y) == tarea.pos for x, y, _ in per.hielo_visible)
                    completo = contrato.iniciado and contrato.carga_inicial is not None and (
                        unidad.carga > contrato.carga_inicial
                        and (agotado or unidad.carga >= unidad.capacidad)
                    )
                else:
                    agotado = not any(r["id"] == tarea.clave for r in per.restos_visible)
                    completo = (
                        contrato.iniciado and agotado and contrato.bateria_inicial is not None
                        and unidad.bateria > contrato.bateria_inicial
                    )
                terminado |= agotado
            terminado |= per.fase_final
        if completo or terminado:
            acto = "INFORM" if completo else "FAILURE"
            if contrato.gestor == unidad.id:
                self.cerrar_subasta(ctx, contrato.conversacion, completo)
            else:
                datos = {}
                if tarea.tipo == "hielo" and agotado and completo:
                    datos["hallazgo"] = {
                        **tarea.paquete(), "valor": 0, "tick": per.tick,
                    }
                self.enviar(
                    ctx, unidad, api, contrato.gestor, acto,
                    contrato.conversacion, "contrato", datos, True,
                )
            ctx.contrato = None
            if tarea.tipo == "rescate":
                ctx.rescate = None

    def recibir_politica(self, ctx, unidad, per, api, acto, sender, cid, content):
        ronda = int(content["ronda"])
        if ronda != per.tick // PERIODO_VOTO:
            return
        if acto == "REQUEST":
            if not self.es_coordinador(ctx, sender, ronda):
                return
            ranking = preferencias(ctx, unidad, per)
            self.enviar(ctx, unidad, api, sender, "INFORM", cid, "politica", {
                "ronda": ronda, "ranking": ranking,
            })
        elif acto == "INFORM" and "ranking" in content:
            eleccion = ctx.eleccion
            ranking = tuple(content["ranking"])
            if (
                eleccion and ronda == eleccion.ronda and sender in eleccion.invitados
                and len(ranking) == 4 and set(ranking) == set(ORDEN_POLITICAS)
                and per.tick < eleccion.cierre
            ):
                eleccion.votos[sender] = ranking
        elif acto == "INFORM" and "politica" in content:
            politica = content["politica"]
            if politica in POLITICAS and ronda > ctx.version_politica and self.es_coordinador(
                ctx, sender, ronda
            ):
                self.aplicar_politica(ctx, unidad, per, ronda, politica)

    def aplicar_politica(self, ctx, unidad, per, ronda, politica):
        anterior = ctx.politica
        ctx.politica = politica
        ctx.version_politica = ronda
        self.telemetria["aplicaciones"].append((ronda, unidad.id, per.tick, anterior, politica))
        if anterior != politica:
            self.telemetria["eventos"]["cambio_politica_unidad"] += 1

    @staticmethod
    def es_coordinador(ctx, uid, ronda):
        # Una cohorte conocida al inicio. La rotación alterna el origen de la coordinación.
        recargadores = sorted(
            uid for uid, (rol, _) in ctx.censo.items() if rol == "dron_recarga"
        )
        return bool(recargadores) and uid == recargadores[ronda % len(recargadores)]

    def iniciar_eleccion(self, ctx, unidad, per, ronda):
        cuotas = 8 if self.variante == "electorado_amplio" else 3
        invitados = []
        for rol in ("rover", "dron_explorador", "dron_recarga"):
            censo = sorted(
                (uid for uid, (tipo, _) in ctx.censo.items()
                 if tipo == rol and uid != unidad.id),
                key=lambda uid: (indice(uid), uid),
            )
            n = len(censo)
            if n:
                m = min(cuotas, n)
                invitados.extend(censo[(ronda + i * n // m) % n] for i in range(m))
        ctx.eleccion = Eleccion(ronda, per.tick + 22, invitados)
        ctx.eleccion.votos[unidad.id] = preferencias(ctx, unidad, per)
        self.telemetria["eventos"]["elecciones_inicio"] += 1

    def gobernanza(self, ctx, unidad, per, api):
        if self.variante == "politica_fija" or per.fase_final:
            return
        if per.tick <= 4:
            ctx.censo[unidad.id] = unidad.tipo, unidad.pos
            for aliado in per.aliados_visible:
                ctx.censo[aliado["id"]] = aliado["tipo"], tuple(aliado["pos"])
        ronda, desplazamiento = divmod(per.tick, PERIODO_VOTO)
        if ronda and desplazamiento < 2 and self.es_coordinador(ctx, unidad.id, ronda):
            if ctx.eleccion is None and ctx.ultima_ronda != ronda:
                ctx.ultima_ronda = ronda
                self.iniciar_eleccion(ctx, unidad, per, ronda)
        eleccion = ctx.eleccion
        cid = f"voto:{ronda}:{unidad.id}"
        if eleccion:
            if per.tick < eleccion.cierre:
                for _ in range(min(3, len(eleccion.pendientes), ctx.presupuesto_mensajes)):
                    uid = eleccion.pendientes.pop(0)
                    if self.enviar(ctx, unidad, api, uid, "REQUEST", cid, "politica", {
                        "ronda": ronda,
                    }):
                        eleccion.invitados.add(uid)
                return
            quorum = max(2, (len(eleccion.invitados) + 1) // 2 + 1)
            if len(eleccion.votos) >= quorum:
                anterior = ctx.politica
                politica, matriz, puntos = copeland(eleccion.votos.values(), anterior)
                self.telemetria["votaciones"].append({
                    "ronda": ronda, "tick": per.tick, "coordinador": unidad.id,
                    "invitados": sorted(eleccion.invitados), "votos": eleccion.votos,
                    "matriz": matriz, "puntos": puntos, "ganadora": politica,
                    "anterior": anterior, "censo": len(ctx.censo),
                })
                self.aplicar_politica(ctx, unidad, per, ronda, politica)
                # Si continúa la política anterior, reconciliar solo periódicamente.
                if anterior != politica or ronda % 4 == 1:
                    ctx.difusion = sorted(uid for uid in ctx.censo if uid != unidad.id)
                    ctx.difusion_fallos.clear()
            else:
                self.telemetria["eventos"]["elecciones_sin_quorum"] += 1
            ctx.eleccion = None

        if ctx.difusion and ctx.version_politica == ronda and unidad.bateria > 34:
            for _ in range(min(3, len(ctx.difusion), ctx.presupuesto_mensajes)):
                uid = ctx.difusion.pop(0)
                ok = self.enviar(ctx, unidad, api, uid, "INFORM", cid, "politica", {
                    "ronda": ronda, "politica": ctx.politica,
                })
                if not ok and uid not in ctx.difusion_fallos:
                    ctx.difusion_fallos.add(uid)
                    ctx.difusion.append(uid)

    def ir(self, ctx, unidad, per, pos, radio=0):
        return paso_seguro(ctx, unidad.pos, pos, per.grid_size, radio)

    def rover(self, ctx, unidad, per, api):
        if unidad.bateria <= BAJA or unidad.estado == "esperando_recarga":
            ctx.estado = Rover.ESPERANDO_RECARGA
            ctx.objetivo = None
            self.auxilio(ctx, unidad, per, api)
            return ESPERAR if unidad.estado == "esperando_recarga" else ("solicitar_recarga",)
        if unidad.estado == "consumiendo":
            ctx.estado = Rover.CONSUMIENDO_CARRONA
            return ESPERAR

        vuelta, _ = estimar(ctx, unidad.pos, per.base_pos, 2)
        retornar = unidad.carga and (
            per.base_aliada_cerca or ctx.estado == Rover.RETORNANDO
            or unidad.carga >= unidad.capacidad
            or per.fase_final or unidad.bateria <= BAJA + RESERVA + vuelta + 3
        )
        if retornar:
            ctx.estado = Rover.RETORNANDO
            ctx.objetivo = None
            return ("depositar",) if per.base_aliada_cerca else self.ir(
                ctx, unidad, per, per.base_pos, 2
            )
        if per.fase_final:
            ctx.estado = Rover.RETORNANDO
            ctx.objetivo = None
            return ESPERAR if per.base_aliada_cerca else self.ir(
                ctx, unidad, per, per.base_pos, 2
            )

        contrato = ctx.contrato
        if contrato is not None:
            tarea_asignada = contrato.tarea
            if tarea_asignada.tipo == "hielo":
                tarea = "hielo", tarea_asignada.pos
            else:
                tarea = "restos", tarea_asignada.pos, tarea_asignada.clave, "propia"
        else:
            tarea = elegir_tarea(ctx, unidad, per)
        if tarea is not None:
            ctx.objetivo = tarea
            tipo, pos, *detalle = tarea
            if tipo == "hielo":
                ctx.estado = Rover.RECOLECTANDO
                if pos == unidad.pos:
                    if contrato:
                        if not contrato.iniciado:
                            contrato.carga_inicial = unidad.carga
                        contrato.iniciado = True
                    return ("extraer",)
                return self.ir(ctx, unidad, per, pos)
            ctx.estado = Rover.CONSUMIENDO_CARRONA
            if distancia(unidad.pos, pos) <= 1:
                if contrato:
                    if not contrato.iniciado:
                        contrato.bateria_inicial = unidad.bateria
                    contrato.iniciado = True
                return ("consumir_restos", *detalle)
            return self.ir(ctx, unidad, per, pos, 1)

        if unidad.carga:
            ctx.estado = Rover.RETORNANDO
            ctx.objetivo = None
            return ("depositar",) if per.base_aliada_cerca else self.ir(
                ctx, unidad, per, per.base_pos, 2
            )
        ctx.estado = Rover.EXPLORANDO
        return self.ir(ctx, unidad, per, frente(ctx, unidad, per))

    def explorador(self, ctx, unidad, per):
        costo, _ = estimar(ctx, unidad.pos, per.base_pos, 2)
        if (
            per.fase_final or unidad.bateria <= BAJA + RESERVA + costo
            or ctx.estado == Explorador.RETORNANDO_BASE
        ):
            ctx.estado = Explorador.RETORNANDO_BASE
            ctx.objetivo = None
            if not per.base_aliada_cerca:
                return self.ir(ctx, unidad, per, per.base_pos, 2)
            if unidad.bateria < 100:
                return ("recargar_en_base",)
            if per.fase_final:
                return ESPERAR
        ctx.estado = Explorador.PATRULLANDO
        return self.ir(ctx, unidad, per, frente(ctx, unidad, per))

    def recargador(self, ctx, unidad, per):
        costo, _ = estimar(ctx, unidad.pos, per.base_pos, 2)
        if not unidad.carga_recarga or unidad.bateria <= BAJA + costo:
            ctx.estado = Recargador.RETORNANDO_BASE
            ctx.rescate = None
        if ctx.rescate is not None and ctx.estado != Recargador.RETORNANDO_BASE:
            rid, pos = ctx.rescate
            aliado = next((al for al in per.aliados_visible if al["id"] == rid), None)
            if aliado and aliado["estado"] == "esperando_recarga":
                pos = tuple(aliado["pos"])
                ctx.rescate = rid, pos
                if distancia(unidad.pos, pos) <= 1:
                    ctx.rescate = None
                    ctx.estado = Recargador.RETORNANDO_BASE
                    if ctx.contrato:
                        ctx.contrato.iniciado = True
                    return ("recargar_aliado", rid)
            elif distancia(unidad.pos, pos) <= 7:
                ctx.rescate = None
            if ctx.rescate is not None:
                ida, _ = estimar(ctx, unidad.pos, pos, 1)
                vuelta, _ = estimar(ctx, pos, per.base_pos, 2)
                tiempo_rescate = (
                    .12 * (1 + distancia(unidad.pos, pos, 1))
                    + .24 * (1 + distancia(pos, per.base_pos, 2))
                )
                a_tiempo = (
                    not per.fase_final or tiempo_rescate <= per.tiempo_final_restante
                )
                if a_tiempo and unidad.bateria - ida - vuelta > BAJA + RESERVA:
                    ctx.estado = Recargador.EN_RESCATE
                    return self.ir(ctx, unidad, per, pos, 1)
                ctx.rescate = None

        if not per.base_aliada_cerca:
            ctx.estado = Recargador.RETORNANDO_BASE
            return self.ir(ctx, unidad, per, per.base_pos, 2)
        ctx.estado = Recargador.EN_ESPERA
        if not unidad.carga_recarga or unidad.bateria < 100:
            return ("recargar_en_base",)
        return ESPERAR
