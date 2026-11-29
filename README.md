# Simulación Multiagente Competitiva en Marte

## 1. Descripción del proyecto

Trabajo final TB2 de Tópicos en Ciencias de la Computación. Cuatro facciones robóticas recolectan hielo en una grilla marciana de 60 × 45 con visión local, tormentas dinámicas, recarga, carroña y comunicación con costo. Este documento registra el diseño y el desarrollo técnico. Estado actual: **Ares implementada y validada en el motor de 200 y en carga sintética de 400**. La superioridad competitiva sostenida y la acreditación oficial siguen pendientes. La arquitectura y el inicio de implementación fueron aprobados.

## 2. Objetivos

Cubrir las seis sesiones y aspirar a los 20 puntos de la rúbrica. Maximizar el Ratio con estabilidad y consistencia entre semillas y esquinas. Buscar el primer puesto oficial. Mantener cada turno de decisión agregado de 100 unidades propias por debajo de 40 ms con 400 concurrentes. Producir evidencia reproducible y conservar los archivos oficiales.

## 3. Reglas del entorno

- Bases A (0,0), B (59,0), C (0,44) y D (59,44). El enunciado exige al menos 600 unidades de hielo, 150 por cuadrante y 1–5 por celda. El motor busca 165 por cuadrante con un límite de 1000 intentos por cuadrante y agrega depósitos disputados en el centro.
- Batería inicial 100 %. Cada paso cuesta 1 punto porcentual, o 5 si el origen o el destino están en tormenta. Hay ocho direcciones y las diagonales cuestan lo mismo. Pulsos de 0,85 s restan hasta 3 puntos y empujan una celda, incluso a unidades detenidas. Unidades agotadas mueren, pierden el hielo transportado y dejan 20 unidades de combustible si son rovers o 10 si son drones.
- T1 parte del centro y recorre la periferia por las bases, T2 gira cerca del centro y T3 se desplaza estocásticamente. Radio euclídeo 5. El motor expone centros aproximables por trayectoria, sin identificadores, hasta distancia euclídea de radio visual + radio de tormenta + 3.
- Visión Chebyshev de 5, 9 y 7 para rover, explorador y recargador respectivamente. La percepción contiene tick, base, dimensiones, fase final, tiempo restante, cercanía a base, hielo, restos, aliados y rivales visibles, tormentas visibles y mensajes. La vista propia contiene ID, equipo, rol, posición, batería, carga, capacidad, estado, indicador de tormenta y carga de recarga.
- Tick lógico de 0,12 s. Drones deciden cada tick, rovers en ticks pares. Las decisiones y acciones son secuenciales, con percepción reconstruida para cada llamada. Un mensaje puede llegar dentro del mismo tick a una unidad que decide más tarde. Cada entrega ordinaria cuesta 0,5 puntos al emisor y 0,5 al receptor. Las acciones y percepciones previas del mismo tick pueden volver obsoleto un reporte.
- Rovers con batería ≤25 % se detienen, muestran alerta y solicitan auxilio. Los drones regresan a base. El rover tiene capacidad 5, extrae una unidad por acción en la celda del depósito y deposita a distancia Chebyshev ≤2 de su base. Drones recargan en ese mismo radio. Un recargador lleva un servicio por salida y restaura a un rover aliado a distancia ≤1.
- Restos consumibles a distancia ≤1, para sí mismo o en transferencia a un aliado. El equipo limitará transferencias a aliados visibles cercanos. Al agotarse el hielo del mapa aparecen dos tormentas adicionales y comienza el retorno final nominal de 30 s de simulación.
- Interfaz de acciones: `("mover", dx, dy)`, `("extraer",)`, `("depositar",)`, `("solicitar_recarga",)`, `("recargar_aliado", rover_id)`, `("recargar_en_base",)`, `("consumir_restos", restos_id, modo)`, `("esperar",)`. Modo `"propia"` o `("transferir", aliado_id)`.
- API de comunicación: `enviar_mensaje`, `enviar_a_recargador_cercano`, `enviar_a_rover_ocioso_cercano`, `enviar_a_aliados_cercanos`. El acceso se limita a estas operaciones y a las vistas oficiales. El ranking ordena por Ratio descendente, hielo descendente y batería ascendente.

## 4. Estructura del proyecto

| Archivo | Función |
|---|---|
| [Enunciado.pdf](Enunciado.pdf) | Norma académica, 8 páginas. |
| [simulador.py](simulador.py) | Motor oficial, carga dinámica, física y UI. |
| [equipo_base.py](equipo_base.py) | Vistas, utilidades y facción de referencia. |
| [AGENTS.md](AGENTS.md) | Instrucciones permanentes de desarrollo. |
| [README.md](README.md) | Manual técnico, diseño, progreso, resultados y rúbrica. |
| [equipoA.py](equipoA.py) | Facción Ares. |
| [requirements.txt](requirements.txt), [.gitignore](.gitignore) | Dependencias fijadas y exclusión de temporales. |
| [tests/](tests/) | Pruebas unitarias e integración. |
| [experimentos/](experimentos/) | Bancos de prueba real y sintético, con evidencias JSON. |

El entregable académico posterior es `Proyecto_EquipoA.zip` con `equipoA.py` e `Informe_EquipoA.pdf` de máximo 12 páginas estructurado según las seis sesiones.

## 5. Tecnologías utilizadas

Python, Pygame para el motor y su interfaz gráfica, Git para trazabilidad, Poppler para leer el PDF. Ares y las pruebas usan biblioteca estándar, con `unittest` y evidencias JSON. El motor importa `pygame` desde la distribución verificada `pygame-ce==2.5.8` (SDL 2.32.10).

## 6. Requisitos del sistema

Ubuntu con terminal, Python 3 con soporte de entorno virtual y una sesión gráfica para el simulador visual. Se detectó Ubuntu 26.04.1 LTS con Python 3.14.4, sin `pip` ni Pygame en el intérprete de sistema. En esta máquina se creó `.venv` con `--without-pip` y se instaló pip únicamente dentro de ese entorno porque falta `ensurepip`. Se verificó en un segundo entorno limpio la instalación de la dependencia fijada desde su rueda y la ejecución del motor con SDL dummy. La distribución `pygame` no ofreció una rueda para Python 3.14 en esta instalación; `pygame-ce` conserva el mismo import. Para experimentos se registrarán CPU, SO, intérprete, Pygame, modalidad gráfica y carga relevante.

## 7. Configuración del entorno virtual en Ubuntu

Desde la raíz del proyecto. Si Ubuntu no dispone del módulo de entorno virtual para el intérprete seleccionado, instala el paquete correspondiente de la distribución.

```bash
sudo apt install python3-venv
python3 -m venv .venv
source .venv/bin/activate
python --version
python -m pip --version
```

## 8. Instalación de dependencias

```bash
python -m pip install -r requirements.txt
python -m pip check
```

Opcionalmente instala `poppler-utils` con APT para reproducir el análisis documental.

## 9. Comandos detallados para ejecutar el simulador

Con el entorno virtual activo y desde la raíz:

```bash
python simulador.py
```

Espacio pausa o reanuda, +/− alterna 1×/2×/4×, R reinicia y Esc sale. El motor maximiza la ventana cuando SDL lo permite. Este comando lanza partidas con el reloj gráfico. Para reproducibilidad, el futuro banco de pruebas usará paso fijo y semilla registrada.

## 10. Configuración de la letra del equipo

La configuración definitiva es equipo A, clase `EquipoA`, nombre **Ares**, archivo `equipoA.py` y base (0, 0). El motor elige el archivo por letra e invoca `inicializar` con la esquina. El banco experimental instancia la misma clase en B, C y D sin renombrar ni copiar el archivo. El HUD debe mostrar Ares para A. Archivos de rivales ausentes provocan aviso y fallback a EquipoBase.

## 11. Instrucciones para ejecutar las pruebas

Comprobaciones documentales disponibles ahora:

```bash
pdfinfo Enunciado.pdf
pdftotext -layout Enunciado.pdf /tmp/tb2-enunciado.txt
sha256sum Enunciado.pdf simulador.py equipo_base.py
git diff --check
```

Comandos reproducibles desde la raíz con `.venv` activa. Elige un directorio o archivo de salida nuevo para conservar el historial.

```bash
python -m unittest discover -s tests -v
python experimentos/banco.py --semillas 1101 1102 --estrategia base --salida experimentos/resultados/base-repeticion
python experimentos/banco.py --semillas 2101 2102 --letras A B C D --estrategia ares --salida experimentos/resultados/confirmacion-repeticion
python experimentos/carga.py --semilla 1101 --ticks 320 --salida experimentos/resultados/carga-repeticion/1101.json
python experimentos/resumen.py experimentos/resultados experimentos/resultados/resumen-repeticion.csv
```

Casos de aceptación y verificación:


| Capa | Casos y aceptación |
|---|---|
| Unitaria | Frescura y ausencia observable, rutas de vuelta y reserva, transición de cada estado, costo y plazo de mensajes, puja y empate, expiración y voto cíclico. |
| Funcional e integración | Carga por letra, reinicio, visión, ticks pares, depósito, tormenta en origen/destino, empuje al rover detenido, consumo propio y transferencia, caso D, fallo de mensajes, bajas, rescate y fase final. Verificar aislamiento repitiendo una secuencia de vistas y mensajes con cambios en el estado privado de terceros. |
| Protocolos | Escenarios con dos observadores, dos asignadores, retardo por orden, agotamiento, empate y caída del ganador. Verificar exclusividad por conversación, medir conflictos entre conversaciones y comprobar cambio efectivo de pesos y umbrales. |
| Motor oficial, 200 | Cuatro bases con estrategia EquipoBase como línea base, seguida de una facción candidata contra tres referencias. Misma semilla y paso fijo por par, rotación A–D y registro de posiciones iniciales. Contrastar cadencia de fase final, supervivencia, ranking y partidas completas. |
| Carga sintética, 400 | Cuatro facciones con 100 vistas cada una y composición 60/30/10. Reproducir cadencia y densidad, bandejas vacías y cargadas, tormentas y expiraciones simultáneas. Registrar costo de decisiones y aislar comparativamente el costo del arnés. |
| Motor oficial, 400 | Repetir partidas y profiling con la distribución oficial de 400 si el curso la facilita. Medir también fluidez con ventana maximizada y el modo de pantalla que requiera el curso. |
| Comparación y regresión | Ablaciones pareadas de cooldown, CNP, navegación y gobernanza fija frente a dinámica. Separar baja y alta exposición a tormentas, calibración y confirmación. Ejecutar pruebas funcionales y de rendimiento tras cada optimización. |

Propuesta inicial de semillas de calibración 1101–1110 y confirmación 2101–2110, cuatro esquinas por semilla. La variante sin cooldown conserva límites de seguridad y se ejecutará solo en pruebas. Registrar final natural, agotar un límite de tiempo externo predeclarado como partida truncada, y conservar errores y semillas adversas. Informar tasa de partidas completas, diferencias pareadas y dispersión. Como el mapa no se agota necesariamente, una partida truncada solo aporta métricas al corte. La aleatoriedad del entorno se fija antes de construir el motor y el agente usa PRNG privado si lo necesita. Registrar paso fijo y secuencia de invocación, pues un mismo seed gráfico con distinto `dt` no reproduce la trayectoria.

## 12. Arquitectura de la solución

La solución usa un único archivo competitivo, con componentes internos. Los dos bancos de pruebas y su instrumentación se ejecutan fuera de esa unidad.

```text
UnidadVista + Percepcion + API
  -> Adaptador del equipo -> contexto privado del ID
     -> memoria espacial y validación de bandeja
     -> FSM y utilidad <-> navegación y energía
     -> ACL <-> CNP y gobernanza Copeland
     -> tupla oficial + contadores de salida
```

`inicializar` llama al padre y reinicia configuración y contextos. `decidir_unidad` mide el tiempo de todo el trabajo del callback, procesa entradas, aplica salvaguardas, decide y devuelve. Los agentes almacenan compromisos y política propia. Caches dinámicas son privadas o puramente memoizadas sobre las mismas entradas ya autorizadas para el lector. Geometría estática por tick/rol y tablas inmutables pueden compartirse. Los candidatos se forman desde percepción o mensajes. La evaluación externa puede observar métricas del motor de forma aislada, sin devolver información al agente ni cambiar reglas. El código competitivo no inspeccionará miembros internos de la API ni del simulador.

## 13. Algoritmos implementados por cada sesión

Los componentes de esta sección están **implementados**. La evidencia funcional y experimental se registra por separado.

### Sesión 1 · Creencias y patrulla

Diccionario de celdas por agente con cantidad y tick de última evidencia. Restos indexados por ID con coordenada, combustible y tick. Reconciliar ausencias únicamente dentro de la huella visual, usar prioridad de evidencia reciente y observación directa, y conservar temporalmente las invalidaciones para impedir reintroducción por mensajes atrasados. Para tormentas, asociación local por cercanía entre pocas muestras consecutivas, TTL corto y predicción conservadora en cruces. Patrulla por teselas escalonadas con fase determinista según ID, base y tamaño de mapa, dando prioridad a fronteras locales y primeras zonas alcanzables con retorno. La fase por ID distribuye los sectores iniciales y la selección se adapta a las visitas recientes y a la reserva estimada de cada agente. El banco mide cobertura y observaciones repetidas de la facción.

### Sesión 2 · FSM, objetivos y rutas

| Rol y estado | Transición |
|---|---|
| Rover OCIOSO | Evalúa hielo/contratos y carroña. En ausencia de candidato toma una frontera y pasa a EXPLORANDO. |
| Rover EXPLORANDO | Pasa a RECOLECTANDO o CONSUMIENDO_CARRONA al elegir tarea; reevalúa al agotar la frontera. |
| Rover RECOLECTANDO | Se aproxima, extrae y reevalúa; vuelve a OCIOSO si se agota el objetivo vacío de carga, o a RETORNANDO por capacidad, fin, plazo o reserva. |
| Rover RETORNANDO | Deposita a distancia ≤2; vuelve a OCIOSO en fase normal y permanece en repliegue al final. |
| Rover CONSUMIENDO_CARRONA | Se aproxima a distancia ≤1, elige propia/transferencia, inicia una sola vez y espera; vuelve a OCIOSO o RETORNANDO cuando termina o se invalida el resto. |
| Rover ESPERANDO_RECARGA | Prioridad para batería ≤25 %. Emite REQUEST, activa la acción de auxilio si aún está activo y espera con reintentos. Vuelve a evaluar tareas tras confirmación observable de batería y estado. |
| Explorador PATRULLANDO | Recorre su sector y reporta hallazgos valiosos; retorna por reserva, ≤25 % o fase final. |
| Explorador RETORNANDO_BASE | Recarga dentro del radio de base. Reanuda patrulla con margen suficiente en fase normal; se repliega en fase final. |
| Recargador EN_ESPERA | Espera en base con carga. Pasa a EN_RESCATE al aceptar una adjudicación viable para rover detenido. |
| Recargador EN_RESCATE | Actualiza posición desde observación o mensaje, recarga a distancia ≤1. Pasa a RETORNANDO_BASE al completar, perder la tarea o comprometer su reserva. Considera el tiempo restante durante la fase final y reporta hallazgos en tránsito. |
| Recargador RETORNANDO_BASE | Regresa, repone batería y carga y pasa a EN_ESPERA. |

Primero aplicar reglas de batería y viabilidad. En fase final se suspenden tareas nuevas de extracción y se priorizan depósitos alcanzables y rescates viables de carga en riesgo. Para navegación, usar camino directo Chebyshev en trayecto claro y A* local de ocho vecinos con expansiones acotadas al detectar peligro. Replanificar ante riesgo nuevo, empuje o cambio de objetivo. Si se agota el presupuesto, escoger paso seguro de menor costo estimado o esperar si avanzar agrava el riesgo. Mantener compromiso de corto plazo para evitar oscilaciones. Comparar la duración de consumo, el combustible aprovechable propio y el beneficio verificable de transferir a un aliado crítico cercano.

### Sesión 3 · ACL y presupuesto

Usar `datos` con `performative`, `sender`, `conversation_id`, `ontology` y `content`. Contrastar `sender` con `emisor_id`, validar formatos y edad. Ontologías de hallazgo, contrato, auxilio y política. Usar IDs de conversación con emisor, tick y secuencia, y deduplicar por conversación, tipo y emisor. Enviar INFORM de hallazgo o agotamiento al destinatario para quien cambie la decisión. Auxilio: rover → REQUEST → recargador coordinador → AGREE o FAILURE → adjudicación por CNP → INFORM de cierre o FAILURE. REQUEST no confirma la asignación; la FSM solo acepta un compromiso vigente. Con ausencia de respuesta se reintenta con cooldown y expiración. Registra intentos y envíos aceptados. Un resultado verdadero de la API puede coincidir con muerte del receptor antes de encolar.

### Sesión 4 · Contract Net

Observador de hielo/restos o recargador receptor de una solicitud actúa como gestor local. Preselecciona candidatos por percepción o disponibilidad anunciada, y limita gestores mediante evidencia visible, orden determinista y reservas comunicadas al adjudicar. El gestor omite avisos de hielo si un rover activo ya ocupa la veta y prioriza CNP de hielo si el trayecto del candidato más cercano es de al menos cuatro pasos. CNP: gestor → CFP → candidato(s) → PROPOSE → gestor → ACCEPT_PROPOSAL al ganador y REJECT_PROPOSAL al resto → ganador → INFORM/FAILURE. Plazos por tick compatibles con rovers pares y orden secuencial. Los candidatos mantienen un solo compromiso incompatible y confirman o notifican si su estado cambió antes de recibir el resultado. Una concesión expira por plazo o cierre observable; el gestor reabre solo tras vencimiento o fallo. Usar clave por celda, ID de restos o incidente de rover y retener historia breve para evitar duplicados. Ante varias solicitudes, el dron prioriza urgencia y viabilidad de ida y vuelta. No se puede garantizar exclusión global entre observadores desconectados bajo niebla; se verificará exclusión en subastas con gestor común y se medirá redundancia entre conversaciones, utilizando también adjudicación local y detección visible de competidores por el recurso.

### Sesión 5 · Copeland

Candidatos: Expansión Agresiva (vetas 4–5 u.), Ahorro Energético (trayectos cortos y tormentas), Supervivencia y Carroña (batería y bajas observadas) y Repliegue Final (escasez o ventana final). Cada agente puede construir un orden a partir de batería, riesgo, depósitos ricos accesibles, restos/auxilios percibidos y fase. El electorado rotativo se forma por rol e índices espaciados, que reflejan sectores de patrulla. Cada unidad descubre su cohorte a partir de vistas propias en el arranque. El recargador coordinador rota sobre esa cohorte. Enviar rankings mediante INFORM y agregar por ronda y plazo con un coordinador elegido de forma determinista entre participantes identificados. Quórum configurable, desempate por política anterior y orden conservador estable. Difundir cambios y reconciliaciones periódicas por unicast vía API, con un reintento por fallo de envío. Medir cobertura de aplicación y convergencia, incluida pérdida de receptores; mantener política local válida durante desincronizaciones. La fase final oficial activa repliegue local de inmediato aunque la difusión siga en curso. Conservar matriz, abstenciones, elección, latencia y pesos aplicados por rol.

### Sesión 6 · Rendimiento

Top K de objetivos baratos antes de A*, candidatos y expiraciones acotados, mapas dispersos, sectores precalculados por unidad y riesgos locales perezosos por entrada autorizada. Sumar `time.perf_counter()` por tick, incluidos métodos CNP, envío por API y gobernanza ejecutados dentro de cada callback. Exportar después de la partida. Medir también motor completo y, en sesión gráfica, tiempo de cuadro. Usar percentiles por rango más próximo, especificando tamaño de muestra y ticks pares/impares.

## 14. Justificación de las decisiones técnicas

| Elección | Alternativas y limitaciones |
|---|---|
| Diccionarios privados y patrulla sectorizada | Un mapa denso por unidad simplifica indexación pero reserva todo el mapa. Una frontera puramente local se adapta, aunque muchas unidades parten del mismo lugar y pueden elegir el mismo frente. La sectorización reduce esa coincidencia inicial y necesita rebalanceo si hay bajas. |
| Chebyshev + A* acotado | El gradiente de un paso es barato y puede oscilar en bordes de tormenta. A* global tiene mayor costo y envejece con peligros móviles. El horizonte acotado puede perder rodeos largos y requiere margen de seguridad. |
| ACL selectivo y CNP de baja concurrencia | Difusión o subasta amplia encarece cada contrato. Asignación voraz de un candidato es barata, pero ignora viabilidad privada y no valida competencia de pujas. Probar dos candidatos cuando el valor esperado lo justifique. |
| Copeland periódico y electorado rotativo | Una votación de toda la flota por ronda eleva el gasto, y deliberación externa introduciría latencia y dependencias. Copeland admite ciclos mediante puntuación y desempate explícitos. La representación puede sesgar la decisión y el envío de política a cada unidad sigue siendo costoso. |
| Un archivo con componentes internos | Facilita carga y empaquetado directo. Requiere límites conceptuales y pruebas dirigidas para mantener legibilidad. |

## 15. Formulaciones matemáticas utilizadas

Formulaciones del enunciado y aproximaciones empleadas en el controlador.

- Ratio = hielo depositado / batería consumida acumulada. El motor usa 0 si el denominador es ≤0,0001.
- Frescura lineal: `f(Δt) = max(0, 1 − Δt/TTL)`; cantidad estimada = cantidad observada × frescura. Para un objetivo confirmado agotado, cantidad 0 desde el tick de confirmación.
- Distancia `d∞ = max(|Δx|, |Δy|)`. Llegada a radio Chebyshev r usa cota inferior `max(0, d∞ − r)`.
- Costo de ruta `C = n + 4m + 3 E[P]`, con n pasos, m pasos con origen o destino expuesto y P pulsos previstos. El estimador barato de Ares toma hasta cinco muestras equidistantes sobre el trayecto y estima `n + 4 Σ riesgo(muestra)`. A* penaliza el máximo entre riesgo del origen y el destino de cada paso. La reserva y el recálculo ante empuje cubren parte de la incertidumbre que queda.
- `U = w1 ĝ − w2 ĉ + w3 ô − w4 r̂`. Normalizar a [0,1]: `ĝ` es hielo útil esperado dividido por capacidad; `ĉ` es costo de movimiento de aproximación más retorno escalado por batería de referencia; `ô` es combustible útil propio o ponderado de un aliado cercano, escalado por 20; `r̂` captura exposición esperada, empuje e incertidumbre. Para retorno se valora la carga conservada. Filtrar previamente objetivos inviables por batería restante, tiempo y reserva.
- Puja `B = a V − b D − c R + d M + e L`. V es rendimiento esperado ajustado por urgencia, D distancia/energía estimada normalizada, R riesgo, M margen de batería al terminar, L carga libre para hielo y capacidad de servicio para rescate. Magnitudes escaladas a [0,1]. Empate por menor costo estimado, mayor batería remanente y después ID.
- Copeland: para cada par i,j, `M[i,j]` cuenta preferencias estrictas por i frente a j. Puntuar +1 por mayoría, −1 por derrota y 0 por igualdad. Maximizar la suma de comparaciones.
- Costo nominal de N entregas aliadas = `N × (0,5 + 0,5)`. El motor recorta cada cargo a la batería restante. Registrar costo efectivo por instrumentación de pruebas separada si es viable y etiquetar el resto como estimación nominal.
- Cobertura acumulada = celdas únicas en huellas observadas / 2700. Solapamiento reportado como proporción de observaciones repetidas, distinguiendo repeticiones dentro de un mismo tick, revisitas deliberadas y repeticiones de patrulla. Marcar viaje redundante cuando varios aliados se comprometen al mismo objetivo exclusivo y cuantificar pasos/gasto que no producen servicio.

## 16. Parámetros, pesos y umbrales de los algoritmos

Valores de la implementación actual. La reserva y el presupuesto de ruta se calibraron de forma incremental; los pesos son candidatos vigentes. El umbral de 25 % es obligatorio.

| Política | (w1,w2,w3,w4) | Hielo mínimo de reporte | Cooldown de hallazgo, ticks |
|---|---|---:|---:|
| Expansión Agresiva | (0,55; 0,22; 0,08; 0,15) | 4 | 32 |
| Ahorro Energético | (0,34; 0,36; 0,08; 0,22) | 4 | 56 |
| Supervivencia y Carroña | (0,18; 0,24; 0,36; 0,22) | 4 | 48 |
| Repliegue Final | (0,45; 0,22; 0,03; 0,30) | Sin reportes de vetas en fase final | 72 |

TTL de hielo 120 ticks, restos 80 y trayectoria reciente 8. Top 4 de hielo, hasta 6 restos, A* de 20 expansiones, dos invitados por subasta, 4 ticks de puja de rescate y 8 de recursos. Bloque de avisos de recurso cada 20 ticks por emisor además del cooldown por incidente. Presupuesto de hasta cuatro envíos directos por callback, con excepción del REQUEST de auxilio y aviso selectivo mediante helpers. Puja inicial `(a,b,c,d,e) = (0,35; 0,25; 0,15; 0,15; 0,10)`. Ronda Copeland cada 240 ticks, hasta tres invitados por rol más el voto del coordinador y quórum mayoritario sobre invitaciones aceptadas más el coordinador. Reserva adicional inicial de 6 puntos sobre el umbral para desplazamientos productivos; estimar regreso de un dron con margen de 25 %. Medir y ajustar radios, TTL, concesión y reintentos según la latencia real del protocolo y la relación entre costo y tareas atendidas. Los umbrales de auxilio son independientes de los filtros de hallazgos.

## 17. Estrategia competitiva

Explotar primero vetas ricas alcanzables desde la propia esquina y encadenar depósitos pequeños en desvíos cortos para llenar carga. Filtrar viajes por rendimiento marginal y reserva para depositar antes de pedir auxilio. Usar sectores de patrulla que aporten hallazgos accionables, reconociendo que su consumo entra en el denominador. Asignar CNP preferentemente a tareas que cuestan más en viajes duplicados que en mensajes. Priorizar restos con alto combustible aprovechable y rescates que recuperen capacidad productiva o permitan depositar hielo. Evitar el centro cuando el costo proyectado de tormenta reduzca el rendimiento. Replegar y asegurar depósitos en fase final. Comparar contra EquipoBase y reportar tanto hielo como eficiencia y posición para distinguir una mejora del Ratio de una menor actividad.

## 18. Progreso de implementación de las seis sesiones

| Sesión | Estado | Próxima comprobación |
|---|---|---|
| 1 | Implementada | Ausencia observable, envejecimiento y cobertura. |
| 2 | Implementada | Transiciones FSM, seguridad, carroña y cierre. |
| 3 | Implementada | Forma ACL, auxilio, reintentos y costo. |
| 4 | Implementada | Ciclo CNP por tarea, expiración y redundancia. |
| 5 | Implementada | Preferencias, ciclos, aplicación de política e impacto. |
| 6 | Implementada | Presupuesto, perfiles y escenarios 200/400. |

Criterios de estado: pendiente implica falta de diseño o dependencia; diseñado dispone de especificación; implementado está integrado en código; validado exige prueba y evidencia trazable.

## 19. Registro de cambios y mejoras

- Fase 1 · Se leyeron las ocho páginas, se contrastó el motor y se analizó EquipoBase. Se creó AGENTS.md y se reemplazó el README inicial de dos encabezados duplicados por esta documentación.
- Fase 2 · Se seleccionaron arquitectura de contextos privados, FSM, A* acotado, ACL selectivo, CNP local y Copeland. Quedan por confirmar los parámetros, el formato final y la estrategia de escala.
- Preparación · Se fijó equipo A y se creó `.venv`, `requirements.txt`, `.gitignore` y el banco a paso fijo. Se guardaron dos partidas completas de línea base.
- Percepción y FSM · Se creó `equipoA.py` con memoria privada y A* acotado. Se midió la primera partida completa antes de introducir los protocolos.
- Coordinación · Se integró ACL/CNP. La prueba de 350 ticks registró adjudicaciones y cierres de los tres tipos de tareas. Se observó alta frecuencia de subastas sin cierre exitoso. Se escalonaron avisos, se eliminó el INFORM inicial cuando el CFP ya transporta el hallazgo y se priorizaron subastas con trayectos suficientemente largos para justificar el costo.
- Gobernanza · Se instrumentaron votos, matriz por pares y aplicación efectiva por ID, sin lectura de telemetría desde el agente. El banco externo calcula convergencia sobre agentes vivos al emitirse el resultado.
- Rendimiento · La prueba sintética inicial detectó un máximo de 48,15 ms. Se redujeron expansiones, se trasladó el orden de sectores a la inicialización privada y se acotó el filtrado. Se conservó el pico original.
- Validación · Pruebas de aislamiento, agotamiento, evasión, auxilio, pujas, contrato CNP, ciclos Copeland y carga por el motor. Se ejecutaron comparaciones pareadas y ablaciones con evidencias independientes.

## 20. Pruebas ejecutadas

Revisión estática inicial: extracción por `pdftotext -layout`, comprobación de 8 páginas numeradas y revisión de tablas de energía y rúbrica y fórmulas 1 y 2. Revisión de las acciones, despacho y carga dinámica por lectura del motor y de la plantilla. Se verificaron la instalación limpia, `pip check`, apertura de la interfaz con SDL dummy, carga de Ares y reinicio. Pasaron 15 pruebas mediante `unittest`, incluidas regresiones de reserva temporal, depósito, cambio de política y coordinación. Las corridas conservan resumen y trazas crudas en [experimentos/resultados](experimentos/resultados/).

Huellas SHA-256 de las fuentes:

| Fuente | SHA-256 |
|---|---|
| Enunciado.pdf | `6e3ac5933dc769e2341428377482351189474afb9eafe1b953c25f3fc0e0372d` |
| simulador.py | `04bc483d5794e264d2a146429ef5f47644ce0fe58ff461cf41c37c49933d3f89` |
| equipo_base.py | `9280dd328c5c49ab383f825c391eed33387e9e9ad4207efdeefe0fbb258a1de7` |

## 21. Resultados experimentales

Cada corrida tiene una salida JSON con protección contra sobreescritura con semilla, esquina, composición, versión y hashes, entorno, parámetros, rivales, paso fijo, modalidad, final o corte y métricas. El banco registra Ratio, hielo, batería, mensajes y energía de comunicación, cobertura, solicitudes de movimiento concurrentes hacia la misma veta como aproximación de redundancia, subastas, recargas, restos, mortalidad, cambios de política, latencias y posición. Conservar por separado trazas de transición, conversaciones, matrices de votos y latencias. Mantener separados el motor de 200, la carga sintética de 400 y el motor oficial de 400 si se obtiene.

### Línea base y rotación de esquinas

Dos partidas iniciales con cuatro EquipoBase terminaron naturalmente. A obtuvo 243 y 173 unidades, con Ratios 0,016112 y 0,013189 para 1101 y 1102. La primera versión de Ares (solo memoria, FSM y gestión reactiva) obtuvo 0,003558 y gastó 44 964,5 puntos de batería con la semilla 1101. La configuración previa al último ajuste de CNP obtuvo 0,014032 y gastó 13 113 puntos en la misma semilla. La optimización fue incremental, con diferentes duraciones de partida.

Confirmación de la configuración anterior al filtro de costo de CNP, en ocho partidas completas. Cada referencia reproduce la misma semilla y esquina con cuatro EquipoBase. Los empujes pueden cambiar el consumo de aleatoriedad a medida que las decisiones divergen.

| Semilla | Esquina | Ratio EquipoBase | Ratio Ares | Hielo Ares | Muertas Ares/Base | Puesto Ares |
|---|---|---:|---:|---:|---:|---:|
| 2101 | A | 0,017714 | 0,014403 | 151 | 0/19 | 4 |
| 2101 | B | 0,016957 | 0,012317 | 180 | 2/14 | 4 |
| 2101 | C | 0,012720 | 0,013033 | 148 | 1/16 | 4 |
| 2101 | D | 0,015017 | 0,013218 | 203 | 3/19 | 3 |
| 2102 | A | 0,016308 | 0,008118 | 168 | 7/24 | 4 |
| 2102 | B | 0,020231 | 0,008898 | 203 | 6/28 | 3 |
| 2102 | C | 0,008658 | 0,012097 | 200 | 11/43 | 3 |
| 2102 | D | 0,014555 | 0,009280 | 210 | 10/20 | 3 |

### Confirmación del código competitivo actual

La nueva selección de CNP se evaluó contra tres EquipoBase con las mismas dos semillas reservadas y rotación de esquinas. Las ocho partidas terminaron naturalmente. La media del Ratio fue 0,013192 frente a 0,015270 de las esquinas correspondientes en la línea base. Ares ganó dos partidas de la rotación y tuvo una media de 3 bajas frente a 22,875. El rendimiento en la esquina A quedó por debajo de EquipoBase en ambas semillas.

| Semilla | Esquina | Ratio EquipoBase | Ratio Ares | Hielo Ares | Muertas Ares/Base | Puesto Ares |
|---|---|---:|---:|---:|---:|---:|
| 2101 | A | 0,017714 | 0,014806 | 154 | 0/19 | 3 |
| 2101 | B | 0,016957 | 0,018869 | 203 | 1/14 | 1 |
| 2101 | C | 0,012720 | 0,018694 | 170 | 0/16 | 1 |
| 2101 | D | 0,015017 | 0,014773 | 203 | 1/19 | 2 |
| 2102 | A | 0,016308 | 0,007480 | 159 | 4/24 | 4 |
| 2102 | B | 0,020231 | 0,007934 | 178 | 6/28 | 4 |
| 2102 | C | 0,008658 | 0,011174 | 200 | 7/43 | 3 |
| 2102 | D | 0,014555 | 0,011810 | 219 | 5/20 | 3 |

En esas partidas Ares registró 62 cierres exitosos de subastas de hielo, 13 de restos y 504 de rescate. El motor observó 504 recargas y 66 consumos de restos. El cierre de restos exige desaparición y ganancia de batería observable del consumidor para los contratos de consumo propio. Esta inferencia puede omitir éxitos si hay gastos de energía simultáneos. El motor cuenta consumos directamente. De 17 decisiones Copeland, 12 alcanzaron el 100 % de aplicación de la versión entre los vivos al resolver y el último receptor se registró a lo sumo a los 22 ticks. En cuatro rondas la decisión repetida mantuvo la política local sin difundir la nueva versión. La otra difusión parcial se aplicó a 48 de 49 unidades vivas. La cobertura media fue 72,59 % para Ares y 97,31 % para la referencia. El desplazamiento representó 88,9 % del gasto de Ares y el desplazamiento de exploradores por sí solo 47,4 %. Se midieron 7193 puntos por comunicación y 6596,5 por pulsos.

Con el nuevo filtro de costo, la comparación frente a una versión sin CNP obtuvo los siguientes resultados en A. La variante activa reduce la redundancia estimada en ambos pares. El efecto sobre el Ratio sigue dependiendo de la semilla.

| Semilla | Ratio con CNP | Ratio sin CNP | Movimientos redundantes con/sin CNP | Mensajes con/sin CNP |
|---|---:|---:|---:|---:|
| 1101 | 0,014909 | 0,014093 | 591 / 636 | 767 / 573 |
| 1102 | 0,009516 | 0,012111 | 519 / 541 | 822 / 492 |


### Ajuste de patrulla y reproducibilidad

Se probó una alternativa que asigna explícitamente el primer destino de cada explorador entre teselas de ocho celdas alcanzables con retorno. Mejoró el Ratio de A en las semillas de calibración 1101 y 1102 (0,015746 y 0,010531) y ganó en A con 2101 (0,017090). En 2102 bajó a 0,005481 y, en calibración, cubrió menos mapa que la configuración normal. Se conservó la patrulla normal por su mejor peor caso entre las dos semillas reservadas. El banco reproduce la alternativa con `--variante sectores_escalonados` y el comparativo queda en `patrulla-escalonada/` y `patrulla-confirmacion/`.

La repetición de la partida A/1101 del código competitivo actual reprodujo exactamente el ranking, métricas de juego, posiciones, cierre y trazas, dejando aparte tiempos y procedencia del banco. El [CSV consolidado](experimentos/resultados/resumen.csv) indexa las partidas completas y truncadas por archivo, versión y semilla. Los perfiles sintéticos se conservan en JSON aparte.

### Ablaciones diagnósticas

Par de semillas 1101 y 1102 en A, con el mismo código previo al filtro de costo. El indicador de redundancia cuenta solicitudes de movimiento concurrentes por veta reconocida; no permite identificar todos los viajes completados ni su contrafactual exacto.

| Variante | Ratio 1101 | Ratio 1102 | Mensajes 1101/1102 | Redundancia estimada 1101/1102 |
|---|---:|---:|---:|---:|
| Normal | 0,014032 | 0,010720 | 991 / 637 | 615 / 521 |
| Sin CNP | 0,015142 | 0,012110 | 561 / 493 | 637 / 541 |
| Sin cooldown | 0,012035 | 0,008910 | 1639 / 1480 | 508 / 419 |
| Política fija | 0,013418 | 0,010210 | 877 / 640 | 616 / 522 |
| Electorado amplio | 0,014090 | 0,011340 | 1043 / 716 | 613 / 523 |

CNP redujo el indicador de redundancia en ambos pares, pero la variante sin CNP obtuvo mayor Ratio. La supresión de cooldown elevó el gasto y redujo el Ratio. La política dinámica mejoró el Ratio en ambos pares frente a la fija; las dos partidas dinámicas registraron 591 y 570 puntos de batería por pulsos de tormenta. Estas muestras permiten orientar el ajuste y tienen alcance limitado. La primera elección aplicó su política a 49/49 y 50/50 agentes vivos en 18 ticks, respectivamente. Las rondas con decisión repetida pueden omitir difusión y muestran menor aplicación de la versión específica. Los JSON conservan matrices y aplicaciones.

La mayor partida del denominador corresponde a desplazamiento, con gastos secundarios de pulsos y mensajería. La reducción de mortalidad coincide con supervivencia y actividad prolongadas; el objetivo de eficiencia también depende de aumentar hielo depositado y acortar el tiempo de exploración sin hallazgos.


## 22. Análisis de complejidad computacional

Para un callback con V entradas visibles, S entradas recordadas, M mensajes, T tormentas, K objetivos finalistas y E expansiones por búsqueda, reconciliar memoria cuesta O(V + S + M) más el trabajo de los handlers. Ordenar candidatos de recursos cuesta O(S log S) y el reporte selectivo, O(V log V). El agente estima rutas para hasta K objetivos y navega solo al elegido. La expansión con heap cuesta hasta O(E·(T + log E)) con 8 vecinos y memoización local de riesgo; la asociación de tormentas recientes cuesta O(T²). El caso directo en cielo despejado evita el heap. La memoria privada espacial es O(W·H) en el peor caso por agente, más restos y conversaciones con caducidad.

Con b candidatos, CNP intercambia O(b) mensajes por subasta y selecciona entre hasta b pujas. Copeland compara p políticas para v rankings en O(v·p²); difundir una decisión precisa O(receptores) envíos. Un tick suma el costo de sus N callbacks. La telemetría conserva trazas lineales en los eventos y ticks del experimento. Los helpers de cercanía del motor pueden recorrer o clasificar la flota; el unicast por ID usa búsqueda directa. El costo de construir percepciones y renderizar se registra aparte del callback.

## 23. Análisis de rendimiento

Pendiente de mediciones. Para cada tick (t), `latencia(t) = suma del tiempo de los callbacks propios de ese tick`. Registrar media, P95, P99 y máximo en ms, separando número de callbacks, ticks pares e impares, y arranque, crisis y cierre. A 100 unidades se esperan hasta 100 callbacks propios en tick par y hasta 40 en impar con la composición académica. Con el motor suministrado son hasta 50 y 20. El criterio de aceptación es máximo observado <40 ms en el escenario de escala requerido; informar picos, entorno, partidas y tamaño de muestra. Construir línea base antes de ajustar presupuestos, medir efecto de cada optimización y revisar por separado la fluidez gráfica.

### Perfil de la versión actual

El motor de 200 registró un máximo de 18,08 ms en las ocho partidas de confirmación. En el arnés sintético cada equipo ejecuta hasta 100 decisiones por tick par y 40 por tick impar. Las corridas de 320 ticks ejercitan cargas concurrentes, tormentas, mensajería y fase final. Los valores son por facción en ms y el máximo global observado del perfil actual fue 30,28 ms. La primera prueba anterior de escala conserva su pico de 48,15 ms.

| Semilla sintética | Facción | Media | P95 | P99 | Máximo |
|---|---|---:|---:|---:|---:|
| 2101 | A | 6,00 | 11,18 | 14,13 | 22,10 |
| 2101 | B | 7,65 | 17,11 | 22,30 | 27,68 |
| 2101 | C | 6,74 | 13,98 | 18,15 | 19,68 |
| 2101 | D | 6,60 | 12,60 | 14,81 | 20,58 |
| 2102 | A | 7,85 | 17,64 | 19,50 | 20,26 |
| 2102 | B | 8,41 | 19,00 | 20,96 | 30,28 |
| 2102 | C | 7,43 | 14,67 | 17,22 | 24,38 |
| 2102 | D | 7,39 | 14,43 | 16,14 | 17,56 |

El arnés somete a carga el callback sin representar un torneo ni la física completa. Se mantienen separadas la prueba de compatibilidad con SDL dummy y la validación oficial en pantalla completa, pendiente de motor y entorno del curso.

## 24. Errores identificados y soluciones aplicadas

Hallazgos del motor original y tratamiento en el agente o en las pruebas.

| Hallazgo | Implicación y tratamiento |
|---|---|
| Flota académica 60/30/10 por equipo frente a 30/15/5 en `_generar_unidades`; HUD y ranking calculan muertas desde 50. | Motor actual con 200. Medir 200 en el original, usar vistas sintéticas de 400 para carga y solicitar al curso una versión oficial o criterio de aceptación para 400. |
| El motor maximiza una ventana redimensionable y el PDF pide escala en pantalla completa. | Registrar modo visual y solicitar criterio de evaluación si fullscreen estricto es obligatorio. |
| `_tick_logico` da tratamiento distinto a D: cuando un rover consume y ve rivales, llama al agente y omite descontar el contador de consumo. | El consumo puede quedar suspendido mientras persista la condición. Evitar reemitir consumo a ciegas, probar en D y documentar duración y tasas por esquina. |
| `actualizar` decrementa el temporizador en la misma actualización que activa los 30 s. | La ventana disponible depende del paso temporal, y rovers solo deciden en ticks pares. Usar tiempo restante observado y reserva de ticks. |
| Geometría en prosa frente a implementación: centro nominal (30,22), motor inicia centros en x=30 e y=22,5. El paso cuesta 5 si cualquiera de sus extremos cae dentro. | Planificar con centros flotantes observados y penalizar ambos extremos; el pulso también puede desplazar en diagonal. |
| `enviar_a_recargador_cercano` prioriza carga disponible y distancia, sin conocer compromisos de la FSM. La vista aliada no incluye carga ni carga de recarga. | Descubrir disponibilidad vía mensajes, confirmar viabilidad en la puja y controlar reintentos. `solicitar_recarga` solo altera el estado, el REQUEST viaja por la API. |
| El motor permite direccionamiento por ID sin filtrar facción para unicast y ciertas acciones son más permisivas que su intención. | Filtrar destinatarios aliados conocidos, recargar solo rovers en auxilio y restringir transferencias a aliados visibles cercanos. Validar con entradas públicas. |
| EquipoBase registra estados privados por ID pero lee mapas y solicitudes compartidos. El hielo conocido carece de caducidad sistemática. | Sirve como referencia intacta, pero la facción propia evitará ese flujo de conocimiento y verificará aislamiento. |
| EquipoBase usa patrulla de 15 sectores con waypoint central, navegación de un paso, selección cercana de hielo, avisos por cooldown y recarga reactiva. No modela costo completo con retorno ni coordina por ACL/CNP/voto. | Medir solapamiento, gasto de avisos y viajes a vetas vacías. Su retorno a base se dispara tarde en algunos recorridos y su lógica de rescate puede duplicar despachos. |
| La terminación exige retirar todo el hielo del mapa. | Puede haber estancamiento con depósitos remotos y pocas unidades. Usar corte predeclarado en evaluación y reportar la fracción de partidas completas. |

## 25. Limitaciones y tareas pendientes

- La política se replica mediante API con presupuesto y plazos por ronda. La proporción aplicada mide recepción efectiva de la versión específica; convergencia completa depende de los receptores vivos y del presupuesto. Cambiar la política local ajusta pesos y avisos, incluido el uso de la fase final pública.
- Requiere confirmación del curso la evidencia válida con 400 unidades y el modo visual exigido. El arnés para 400 es una prueba de carga aislada y no acredita la escala en el motor oficial suministrado.
- La exclusión entre gestores independientes depende de contacto autorizado. Validar el alcance del objetivo antirredundancia y acordar con el curso cómo acreditar conflictos bajo niebla.
- Quedan pendientes la superioridad competitiva sostenida y el desempeño oficial. Se conservan corridas desfavorables y excesos de latencia para análisis. El informe y ZIP quedan para la etapa correspondiente.

## 26. Matriz de cumplimiento de la rúbrica

| Criterio | Puntos | Estado | Trazabilidad y evidencia previstas |
|---|---:|---|---|
| Cumplimiento base y estabilidad | 1 | Validado con motor de 200 | Adaptador `inicializar`/`decidir_unidad`, compatibilidad por letra, reinicio, roles, batería, acciones y partidas completas. |
| Percepción y memoria | 3 | Validada en pruebas y partidas | Actualización/expiración privada y patrulla; pruebas de creencias, cobertura y solapamiento. |
| Utilidad y FSM | 3 | Validación funcional y experimental | Evaluador, navegador y tres FSM; trazas de estados, costo de regreso, tormenta, transferencia, recarga y cierre. |
| FIPA-ACL | 3 | Validado con trazas y ablación de cooldown | Validación, deduplicación, flujo de auxilio y reportes; trazas de performativas y comparación del gasto con/sin cooldown. |
| Contract Net | 3 | Validado funcionalmente; efecto mixto sobre Ratio | Gestor y puja por tipo; trazas completas y ablación en rutas redundantes y hielo por batería. |
| Elección social | 3 | Validada con prueba individual, votaciones y ablaciones | Preferencias, matriz Copeland, resolución de ciclos, entrega de política y comparación de Ratio con alta exposición. |
| Arquitectura y latencia | 3 | Bajo 40 ms en escenarios evaluados; validación oficial de 400 pendiente | Perfil por tick y pruebas de escala, complejidad, media/P95/P99/máximo, máximo <40 ms. |
| Desempeño competitivo | 1 | Pendiente de torneo | Comparación con EquipoBase durante el desarrollo y ranking oficial de cuatro equipos para acreditación. |
| Total | 20 | Pendiente de acreditación oficial | Percepción en `actualizar_creencias`, navegación en `paso_seguro`, utilidad en `elegir_tarea`, roles en `rover`/`explorador`/`recargador`, protocolos en `coordinacion`, `adjudicar` y `gobernanza`; métricas en `decidir_unidad` y bancos externos. |
