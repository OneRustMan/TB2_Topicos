"""Produce un CSV auditable a partir de las corridas del motor original."""

import argparse
import csv
import json
from pathlib import Path


def filas(carpeta):
    """Selecciona la facción evaluada y conserva procedencia y métricas."""
    for ruta in sorted(carpeta.rglob("*.json")):
        corrida = json.loads(ruta.read_text(encoding="utf-8"))
        if corrida["modalidad"] != "motor_original_200":
            continue
        letra = corrida["letra_evaluada"]
        equipo = next(fila for fila in corrida["ranking"] if fila["letra"] == letra)
        eventos = (equipo["protocolos"] or {}).get("eventos", {})
        yield {
            "archivo": str(ruta.relative_to(carpeta)),
            **{
                clave: corrida[clave] for clave in (
                    "semilla", "estrategia", "variante", "completa", "ticks",
                )
            },
            "letra": letra,
            **{
                clave: equipo[clave] for clave in (
                    "posicion", "ratio", "recursos", "bateria", "mensajes",
                    "energia_comunicacion", "cobertura", "movimientos_redundantes_estimados",
                    "recargas", "restos", "activas", "muertas",
                )
            },
            "bateria_pulsos": equipo.get("bateria_pulsos"),
            **equipo["latencia"],
            **{
                f"{tarea}_{estado}": eventos.get(f"subastas:{tarea}:{estado}")
                for tarea in ("hielo", "restos", "rescate")
                for estado in ("inicio", "adjudicada", "completada", "fallida")
            },
            "cambios_politica": eventos.get("cambio_politica_unidad"),
            "sha256_agente": corrida["entorno"]["sha256"].get("equipoA.py")
            if corrida["estrategia"] == "ares" else None,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("carpeta", type=Path)
    parser.add_argument("salida", type=Path)
    args = parser.parse_args()
    registros = list(filas(args.carpeta))
    if not registros:
        parser.error("no hay corridas del motor original")
    with args.salida.open("x", encoding="utf-8", newline="") as destino:
        writer = csv.DictWriter(destino, fieldnames=list(registros[0]))
        writer.writeheader()
        writer.writerows(registros)


if __name__ == "__main__":
    main()
