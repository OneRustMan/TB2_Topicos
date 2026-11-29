"""Variante de calibración de cobertura inicial con sectores escalonados."""

from equipoA import EquipoA, distancia, indice, puntos_sector


class SectoresEscalonados(EquipoA):
    """Escalona primeros destinos sin que los exploradores intercambien memoria."""

    def explorador(self, ctx, unidad, per):
        if not ctx.sectores:
            ctx.sectores = tuple(sorted(
                puntos_sector(per.base_pos, per.grid_size, 8),
                key=lambda p: (distancia(p, per.base_pos), p),
            ))
            ctx.fase = indice(unidad.id)
            alcanzables = [
                punto for punto in ctx.sectores
                if distancia(unidad.pos, punto) + distancia(punto, per.base_pos, 2)
                <= unidad.bateria - 35
            ]
            if alcanzables:
                objetivo = alcanzables[ctx.fase % len(alcanzables)]
                ctx.objetivo = "patrulla", objetivo, per.tick + 50
        return super().explorador(ctx, unidad, per)
