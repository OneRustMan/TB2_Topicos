"""Regresión de decisiones, aislamiento y protocolos de Ares."""

from unittest import TestCase

from equipoA import (
    Contexto, EquipoA, Rover, Tarea, actualizar_creencias, copeland,
    elegir_tarea, paso_seguro, pujar, sobre,
)
from equipo_base import Percepcion, UnidadVista
from simulador import SimuladorMarte


class Api:
    def __init__(self):
        self.envios = []

    def enviar_mensaje(self, uid, asunto, datos):
        self.envios.append((uid, asunto, datos))
        return True

    def enviar_a_recargador_cercano(self, asunto, datos):
        self.envios.append(("A_rec_0", asunto, datos))
        return "A_rec_0"

    def enviar_a_rover_ocioso_cercano(self, asunto, datos, pos_ref):
        self.envios.append(("A_rover_0", asunto, datos))
        return "A_rover_0"


def rover(uid="A_rover_0", posicion=(4, 3), bateria=100, carga=0):
    return UnidadVista(uid, "A", "rover", posicion, bateria, carga, 5, "activo", False)


def percepcion(tick=2, **datos):
    return Percepcion(tick, (0, 0), (60, 45), False, 30, False, **datos)


class EquipoTests(TestCase):
    def setUp(self):
        self.equipo = EquipoA()
        self.equipo.inicializar("A", (0, 0), (60, 45))
        self.api = Api()

    def test_motor_carga_ares_y_reinicia(self):
        motor = SimuladorMarte()
        self.assertEqual(motor.equipos["A"].nombre, "Ares")
        self.assertEqual(len(motor.unidades), 200)
        for _ in range(24):
            motor.actualizar(.02)
        self.assertTrue(motor.equipos["A"].contextos)
        anterior = motor.equipos["A"]
        motor.reiniciar()
        self.assertIsNot(anterior, motor.equipos["A"])
        self.assertFalse(motor.equipos["A"].contextos)

    def test_veta_agotada_dentro_de_vision(self):
        ctx = Contexto(Rover.OCIOSO)
        unidad = rover()
        actualizar_creencias(ctx, unidad, percepcion(hielo_visible=[(4, 3, 4)]))
        actualizar_creencias(ctx, unidad, percepcion(4))
        self.assertEqual(ctx.vetas[(4, 3)].cantidad, 0)
        actualizar_creencias(ctx, unidad, percepcion(124))
        self.assertNotIn((4, 3), ctx.vetas)

    def test_contexto_ajeno_no_transmite_recurso(self):
        self.equipo.decidir_unidad(
            rover(), percepcion(hielo_visible=[(5, 4, 4)]), self.api
        )
        segunda = rover("A_rover_1", (20, 20))
        self.equipo.decidir_unidad(segunda, percepcion(), self.api)
        self.assertNotIn((5, 4), self.equipo.contextos[segunda.id].vetas)

    def test_rover_bajo_solicita_auxilio_acl_una_vez(self):
        unidad = rover(bateria=24)
        accion = self.equipo.decidir_unidad(unidad, percepcion(), self.api)
        self.assertEqual(accion, ("solicitar_recarga",))
        self.assertEqual(self.api.envios[0][2]["performative"], "REQUEST")
        unidad.estado = "esperando_recarga"
        self.assertEqual(
            self.equipo.decidir_unidad(unidad, percepcion(4), self.api), ("esperar",)
        )
        self.assertEqual(len(self.api.envios), 1)

    def test_evasion_tormenta_evitable(self):
        ctx = Contexto(Rover.EXPLORANDO, tormentas=((5, 5, 2),))
        accion = paso_seguro(ctx, (2, 5), (9, 5), (60, 45))
        self.assertEqual(accion[0], "mover")
        self.assertNotEqual(accion[1:], (1, 0))

    def test_copeland_ciclico_retiene_politica(self):
        votos = [
            ("expansion", "ahorro", "supervivencia", "repliegue"),
            ("ahorro", "supervivencia", "expansion", "repliegue"),
            ("supervivencia", "expansion", "ahorro", "repliegue"),
        ]
        ganador, matriz, puntos = copeland(votos, "ahorro")
        self.assertEqual(ganador, "ahorro")
        self.assertEqual(matriz["supervivencia"]["expansion"], 2)
        self.assertEqual(puntos["repliegue"], -3)

    def test_cfp_puja_aceptacion_y_expiracion_hielo(self):
        unidad = rover()
        gestor = UnidadVista(
            "A_expl_0", "A", "dron_explorador", (3, 4), 100, 0, 0, "activo", False
        )
        tarea = Tarea("hielo", (6, 4), (6, 4), 5)

        def mensaje(performativa, contenido):
            paquete = sobre(gestor, performativa, "conv", "contrato", contenido)
            return {"emisor_id": gestor.id, "asunto": "contrato", "datos": paquete}

        self.equipo.decidir_unidad(
            unidad, percepcion(mensajes=[mensaje("CFP", {
                "tarea": tarea.paquete(), "cierre": 8, "vence": 12,
            })]), self.api,
        )
        self.assertEqual(self.api.envios[0][2]["performative"], "PROPOSE")
        accion = self.equipo.decidir_unidad(
            unidad, percepcion(6, hielo_visible=[(6, 4, 5)],
                               mensajes=[mensaje("ACCEPT_PROPOSAL", {})]), self.api
        )
        self.assertEqual(accion[0], "mover")
        self.assertIsNotNone(self.equipo.contextos[unidad.id].contrato)
        self.equipo.decidir_unidad(unidad, percepcion(12), self.api)
        self.assertIsNone(self.equipo.contextos[unidad.id].contrato)
        self.assertEqual(self.api.envios[-1][2]["performative"], "FAILURE")

    def test_recargador_hace_puja_por_rescate_viable(self):
        unidad = UnidadVista(
            "A_rec_0", "A", "dron_recarga", (1, 1), 100, 0, 0, "activo", False, 1
        )
        ctx = Contexto(Rover.OCIOSO)
        tarea = Tarea("rescate", "A_rover_0", (8, 3), 20)
        self.assertIsNotNone(pujar(ctx, unidad, percepcion(), tarea))
        unidad.carga_recarga = 0
        self.assertIsNone(pujar(ctx, unidad, percepcion(), tarea))

    def test_politica_recibida_cambia_objetivo_ante_misma_percepcion(self):
        unidad = rover(posicion=(11, 8), bateria=66)
        per = percepcion(
            258, hielo_visible=[(12, 8, 2)],
            restos_visible=[{"id": "r", "pos": (11, 9), "combustible": 20}],
        )
        ctx = Contexto(Rover.OCIOSO, politica="expansion")
        ctx.censo["A_rec_0"] = ("dron_recarga", (0, 0))
        actualizar_creencias(ctx, unidad, per)
        self.assertEqual(elegir_tarea(ctx, unidad, per)[0], "hielo")
        self.equipo.recibir_politica(
            ctx, unidad, per, self.api, "INFORM", "A_rec_0", "voto:1:A_rec_0",
            {"ronda": 1, "politica": "supervivencia"},
        )
        self.assertEqual(elegir_tarea(ctx, unidad, per)[0], "restos")
        self.assertEqual(ctx.version_politica, 1)

    def test_fase_final_con_carga_prioriza_deposito(self):
        unidad = rover(posicion=(2, 2), carga=3)
        per = percepcion(hielo_visible=[(2, 2, 4)])
        per.fase_final = True
        per.base_aliada_cerca = True
        self.assertEqual(
            self.equipo.decidir_unidad(unidad, per, self.api), ("depositar",)
        )

    def test_restos_se_consumen_a_distancia_uno(self):
        unidad = rover(bateria=55)
        per = percepcion(restos_visible=[{
            "id": "resto", "pos": (5, 4), "combustible": 20,
        }])
        accion = self.equipo.decidir_unidad(unidad, per, self.api)
        self.assertEqual(accion, ("consumir_restos", "resto", "propia"))

    def test_retorno_recargador_en_otra_esquina(self):
        self.equipo.inicializar("D", (59, 44), (60, 45))
        unidad = UnidadVista(
            "D_rec_0", "D", "dron_recarga", (53, 38), 24, 0, 0, "activo", False, 0
        )
        per = Percepcion(2, (59, 44), (60, 45), False, 30, False)
        self.assertEqual(
            self.equipo.decidir_unidad(unidad, per, self.api), ("mover", 1, 1)
        )

    def test_reserva_comunicada_evitar_repetir_trayecto(self):
        unidad = rover("A_rover_3", (6, 5), 92)
        per = percepcion(20, hielo_visible=[(8, 5, 4)])
        ctx = Contexto(Rover.OCIOSO)
        actualizar_creencias(ctx, unidad, per)
        self.assertEqual(elegir_tarea(ctx, unidad, per), ("hielo", (8, 5)))
        self.equipo.recibir_contrato(
            ctx, unidad, per, self.api, "REJECT_PROPOSAL", "A_expl_1", "contrato",
            {
                "tarea": Tarea("hielo", (8, 5), (8, 5), 4).paquete(),
                "ganador": "A_rover_1", "vence": 40,
            },
        )
        self.assertIsNone(elegir_tarea(ctx, unidad, per))
        per.tick = 40
        self.assertEqual(elegir_tarea(ctx, unidad, per), ("hielo", (8, 5)))

    def test_desaparicion_de_restos_no_confirma_consumo_sin_ganancia(self):
        unidad = rover(posicion=(4, 3), bateria=65)
        per = percepcion(18)
        ctx = Contexto(Rover.CONSUMIENDO_CARRONA)
        tarea = Tarea("restos", "objeto", (4, 4), 20)
        self.equipo.comprometer(ctx, "subasta", "A_expl_0", tarea, 30)
        ctx.contrato.iniciado = True
        ctx.contrato.bateria_inicial = 65
        self.equipo.verificar_contrato(ctx, unidad, per, self.api)
        self.assertIsNone(ctx.contrato)
        self.assertEqual(self.api.envios[-1][2]["performative"], "FAILURE")

    def test_recargador_descarta_rescate_sin_tiempo_de_retorno_final(self):
        unidad = UnidadVista(
            "A_rec_0", "A", "dron_recarga", (1, 1), 90, 0, 0, "activo", False, 1
        )
        ctx = Contexto(Rover.OCIOSO)
        ctx.rescate = "A_rover_0", (9, 9)
        per = percepcion(484)
        per.fase_final = True
        per.tiempo_final_restante = .25
        per.base_aliada_cerca = True
        self.assertEqual(self.equipo.recargador(ctx, unidad, per), ("recargar_en_base",))
        self.assertIsNone(ctx.rescate)
