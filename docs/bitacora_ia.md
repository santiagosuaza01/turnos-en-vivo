# Bitácora de uso de IA — Turnos en vivo

Herramienta: **Claude Code** (modelo Claude Opus 5.5), dentro de VS Code.
El proyecto se construyó por etapas; al cerrar cada una se ejecutaron las pruebas y se hizo un commit de git.

## Prompt usado

En todas las etapas se usó el mismo prompt, sin cambios:

```text
Construye "Turnos en vivo", proyecto final de Arquitectura Cliente-Servidor (Python 3.12).
Un negocio (barbería/consultorio) entrega turnos; un kiosko web pide turno, un panel de
operador llama/atiende/cancela, y una pantalla pública muestra la cola EN TIEMPO REAL.
Servidor FastAPI en mi computador, WebSocket para tiempo real, SQLite como base de datos.

ESTILO: Arquitectura Hexagonal (puertos y adaptadores).
turnos/domain/          entidades, patrones y PUERTOS (abc). Solo librería estándar.
turnos/application/     casos de uso + Facade ServicioTurnos
turnos/infrastructure/  adaptadores: SQLiteTurnoRepository, WebSocketNotificador, API FastAPI
turnos/main.py          composition root: aquí y solo aquí se conectan las dependencias
static/                 kiosko.html, operador.html, pantalla.html (HTML+JS simple, sin frameworks)
tests/                  pytest
docs/                   bitacora_ia.md, arquitectura.md, uml (Mermaid)

REGLAS: domain/ no importa application/ ni infrastructure/ ni librerías externas.
application/ solo depende de domain/. Prohibido if/elif sobre tipo o estado: usar polimorfismo.

PATRONES GoF (cada uno resolviendo un problema concreto):
- STATE: EstadoTurno abstracto -> Esperando, Llamado, Atendido, Cancelado.
  Válidas: Esperando->Llamado->Atendido, Esperando->Cancelado, Llamado->Cancelado.
  Inválida = excepción de dominio. Turno delega en su estado.
- STRATEGY: EstrategiaOrden -> PorLlegada y ConPrioridad (preferenciales primero). Se inyecta en Cola.
- FACTORY METHOD: CreadorTurno abstracto -> General "G-001", Preferencial "P-001", Cita "C-001".
  Registro de fábricas para agregar tipos sin modificar código (OCP).
- OBSERVER: puerto Notificador; los casos de uso notifican cada cambio; WebSocketNotificador
  lo transmite a todos los clientes conectados.
- FACADE: ServicioTurnos expone solicitar_turno, llamar_siguiente, atender, cancelar, estado_cola.

Hazlo por etapas en este orden y haz un commit de git al terminar cada una:
1 dominio+tests, 2 aplicación+tests, 3 SQLite, 4 FastAPI+WebSocket+HTML, 5 docs.
En docs/bitacora_ia.md registra cada etapa: el prompt usado (este mismo) y qué generaste.
docs/uml: diagrama de clases en Mermaid con capas y patrones, y uno de secuencia de
"solicitar turno -> notificación a la pantalla".
README con: cómo instalar (requirements.txt), cómo correr (uvicorn) y las URLs de las 3 pantallas.
Al final todos los tests deben pasar.
```

---

## Etapa 0 — Preparación del entorno

**Prompt:** el de arriba. Después se envió un mensaje adicional:
*"continúa. Python 3.12 ya quedó en …/cpython-3.12-macos-aarch64-none/bin/python3.12 — crea el venv del proyecto con ese Python y sigue con la etapa donde ibas."*

**Qué hizo la IA:**

- Detectó que el equipo solo tenía Python 3.9.6 del sistema (sin Homebrew, pyenv ni conda).
- Instaló `uv` en un entorno virtual temporal y con él descargó **Python 3.12.16**, sin tocar el Python del sistema.
- Creó la carpeta `turnos-en-vivo/`, el entorno virtual `.venv` con Python 3.12, el repositorio git (rama `main`) y la estructura de carpetas pedida.
- Configuró la identidad de git solo para este repositorio, porque no había una global.

## Etapa 1 — Dominio + pruebas

**Prompt:** el de arriba (etapa 1: "dominio+tests").

**Qué generó la IA** (`turnos/domain/`, solo librería estándar):

| Archivo | Contenido |
|---|---|
| `excepciones.py` | `ErrorDominio` y sus subclases: `TransicionInvalida`, `TurnoNoEncontrado`, `ColaVacia`, `TipoTurnoDesconocido`, `TipoTurnoDuplicado`, `EstadoDesconocido`, `DatoInvalido`. |
| `estados.py` | **State**: `EstadoTurno` (abc) con `llamar/atender/cancelar` que por defecto lanzan `TransicionInvalida`; `Esperando`, `Llamado`, `Atendido` y `Cancelado` sobrescriben solo las transiciones válidas. Tabla `nombre → clase` para reconstruir el estado desde la BD sin `if/elif`. |
| `turno.py` | Entidad `Turno` (contexto del State): delega cada operación en su estado. `Prioridad` (IntEnum). |
| `fabricas.py` | **Factory Method**: `CreadorTurno` (abc) con el factory method `crear_turno` y la operación `emitir`; `CreadorTurnoGeneral` (G), `CreadorTurnoPreferencial` (P, prioridad alta) y `CreadorTurnoCita` (C). `RegistroFabricas` permite agregar tipos sin modificar código y rechaza tipos o prefijos repetidos. |
| `estrategias.py` | **Strategy**: `EstrategiaOrden` (abc), `PorLlegada` y `ConPrioridad`. |
| `cola.py` | `Cola` (recibe la estrategia por el constructor) y `EstadoCola`, la instantánea inmutable que verán las pantallas. |
| `eventos.py` | `TipoEvento` (StrEnum) y `EventoTurno`, que es lo que viaja hacia los observadores. |
| `puertos.py` | Puertos: `TurnoRepository` y `Notificador` (el Observer). |

**Pruebas** (`tests/`): `test_estados.py` (todas las transiciones válidas e inválidas), `test_fabricas.py` (códigos, registro y un tipo nuevo agregado sin modificar código), `test_cola.py` (las dos estrategias, una estrategia propia inyectada, la instantánea) y `test_arquitectura.py`. Esta última analiza el código con `ast` y verifica que `domain/` solo importe la librería estándar y que no haya `if/elif`, `match`, `isinstance` ni comparaciones con nombres de estado o tipo. Incluye además una prueba que comprueba que el detector sí encuentra infracciones.

**Resultado:** `64 passed`.

## Etapa 2 — Aplicación + pruebas

**Prompt:** el de arriba (etapa 2: "aplicación+tests").

**Qué generó la IA** (`turnos/application/`, depende solo de `domain/`):

| Archivo | Contenido |
|---|---|
| `casos_uso.py` | `SolicitarTurno`, `LlamarSiguiente`, `AtenderTurno`, `CancelarTurno`, `ConsultarEstadoCola` y `ListarTiposDeTurno`. La base `CasoDeUsoQueNotifica` es el sujeto del **Observer**: guarda el cambio y publica un `EventoTurno` con la cola actualizada. `AtenderTurno` y `CancelarTurno` comparten un *Template Method* (`TransicionDeTurno`: buscar → aplicar → guardar → notificar), así no se repite código ni hace falta un `if` sobre la acción. El reloj se inyecta (`type Reloj = Callable[[], datetime]`, sintaxis de Python 3.12). |
| `difusor.py` | `DifusorEventos`: un `Notificador` que reparte cada evento a varios observadores (`suscribir`/`desuscribir`). Si un observador falla, el error queda en el log y los demás reciben el evento igual. |
| `servicio.py` | **Facade** `ServicioTurnos` con `solicitar_turno`, `llamar_siguiente`, `atender`, `cancelar`, `estado_cola` y `tipos_disponibles`. Recibe los casos de uso ya construidos (el cableado se hace en `main.py`) y serializa las operaciones con un `RLock`, para que dos kioskos no reciban el mismo número. |

**Decisión de diseño:** el Facade no crea sus casos de uso, los recibe ya armados. Así se cumple al pie de la letra que las dependencias solo se conectan en el composition root.

**Pruebas:** `tests/dobles.py` agrega adaptadores falsos de los puertos (`RepositorioEnMemoria`, `NotificadorEspia`) y `armar_servicio`, un mini composition root para las pruebas. `test_servicio.py` cubre:

- Numeración consecutiva por tipo, y que se reinicia al día siguiente.
- Las dos estrategias aplicadas a `llamar_siguiente`.
- Cola vacía, transiciones inválidas y turnos que no existen, verificando que en esos casos no se guarda ni se notifica nada.
- 50 hilos pidiendo turno al mismo tiempo sin que se repita ningún número.
- Varios observadores, incluido uno que falla.

`test_arquitectura.py` ahora vigila también `application/`.

**Resultado:** `91 passed`.

## Etapa 3 — Persistencia con SQLite

**Prompt:** el de arriba (etapa 3: "SQLite").

**Qué generó la IA:**

- `turnos/infrastructure/sqlite_repositorio.py`: `SQLiteTurnoRepository`, el adaptador del puerto `TurnoRepository`.
  - Tabla `turnos` con la restricción `UNIQUE (tipo, fecha, secuencia)` y un índice por estado.
  - La numeración se reinicia cada día: `MAX(secuencia)` por tipo y fecha.
  - El estado se guarda por nombre y se reconstruye con la tabla del dominio (`estado_desde_nombre`), sin `if/elif`.
  - Los estados "activos" se piden al dominio (`nombres_estados_activos()`), así que si se agrega un estado nuevo no hay que tocar el SQL.
  - Usa una sola conexión con `check_same_thread=False` protegida con un `Lock`, porque FastAPI atiende las rutas síncronas en varios hilos. Acepta `":memory:"`.
- `tests/test_repositorio.py`:
  - **Pruebas de contrato** que corren contra las dos implementaciones del puerto (memoria y SQLite): insertar, actualizar, turno inexistente, listar activos y numeración por tipo y día.
  - Pruebas propias de SQLite: los datos sobreviven a un reinicio (cerrar y reabrir el archivo), base en memoria, e integración Facade + SQLite con 20 hilos concurrentes.
- `RepositorioEnMemoria` se ajustó para cumplir el mismo contrato: actualizar un id inexistente lanza `TurnoNoEncontrado`.

**Resultado:** `109 passed`.

## Etapa 4 — FastAPI + WebSocket + HTML

**Prompt:** el de arriba (etapa 4: "FastAPI+WebSocket+HTML").

**Qué generó la IA:**

| Archivo | Contenido |
|---|---|
| `turnos/infrastructure/api.py` | Adaptador de entrada FastAPI. Rutas REST: `GET /api/tipos`, `GET /api/cola`, `POST /api/turnos`, `POST /api/turnos/siguiente`, `POST /api/turnos/{id}/atender`, `POST /api/turnos/{id}/cancelar`. WebSocket en `/ws` y las páginas `/`, `/kiosko`, `/operador` y `/pantalla`. Las excepciones de dominio se traducen a códigos HTTP con una tabla (`CODIGOS_HTTP`: 404, 409, 422…); Starlette elige el manejador de la clase más específica, sin `if/elif`. |
| `turnos/infrastructure/websocket_notificador.py` | **Observer** concreto. Los casos de uso son síncronos y corren en hilos; los WebSocket viven en el event loop de asyncio. `notificar` serializa el evento en ese instante y lo mete en una cola con `call_soon_threadsafe`; un único despachador la vacía en orden, así cada pantalla recibe los eventos en el orden en que ocurrieron. La foto inicial que recibe una pantalla al conectarse pasa por esa misma cola. Los clientes caídos se descartan. |
| `turnos/infrastructure/notificador_consola.py` | Segundo observador: escribe cada evento en el log del servidor. |
| `turnos/infrastructure/serializadores.py` | Conversión de dominio a JSON (el formato de transporte no le corresponde al dominio). |
| `turnos/main.py` | **Composition root**: arma SQLite, el `DifusorEventos` con los dos observadores, el registro de fábricas, la estrategia (variable `TURNOS_ESTRATEGIA`), los casos de uso, el Facade y la API. `app = crear_aplicacion()` para `uvicorn turnos.main:app`. |
| `static/kiosko.html` | Botones generados desde `/api/tipos` (un tipo nuevo aparece solo). Muestra el ticket con el número y cuántos turnos hay antes. |
| `static/operador.html` | Puesto (se guarda en `localStorage`), "Llamar siguiente", listas "En atención" (Atendido / Cancelar) y "En espera" (Cancelar). Se actualiza en vivo. |
| `static/pantalla.html` | Pantalla oscura para TV: turno actual grande con su puesto, llamados recientes y próximos. Animación y campanita (Web Audio, tras pulsar "Activar sonido") con cada `turno_llamado`. |
| `static/index.html`, `comun.js`, `estilos.css` | Índice con enlaces a las tres pantallas. Utilidades compartidas: `fetch`, WebSocket con reconexión automática y creación de elementos sin `innerHTML`. Estilos. |

**Cambio en el dominio:** `CreadorTurno` ganó un atributo opcional `descripcion`, para que el kiosko muestre ayuda bajo cada botón sin tener tipos escritos a mano en el HTML.

**Pruebas:**

- `tests/test_api.py` usa `TestClient` sobre el composition root real:
  - Páginas y archivos estáticos.
  - REST: flujo completo y traducción de errores a 404, 409 y 422.
  - WebSocket: estado inicial, cada evento en orden y difusión a varias pantallas. Si una pantalla se va, las demás siguen recibiendo.
  - Elección de la estrategia y que los datos sobreviven a un reinicio.
- `tests/test_websocket_notificador.py` prueba el notificador aislado, con WebSockets falsos: 20 eventos enviados desde otro hilo llegan en orden exacto, y los clientes caídos se descartan.

**Verificación manual:** se levantó `uvicorn` de verdad y un script hizo peticiones HTTP mientras un cliente WebSocket real escuchaba. Llegaron `turno_solicitado`, `turno_solicitado`, `turno_llamado` y `turno_atendido`, en orden. El JavaScript de las páginas se revisó con `node --check`.

**Nota de entorno:** Starlette 1.x sugiere el paquete `httpx2` para su `TestClient`. No se pudo instalar en esta sesión, así que se usa `httpx`, que funciona igual; la advertencia está filtrada en `pyproject.toml`.

**Resultado:** `131 passed`, estable en 5 corridas seguidas.

## Etapa 5 — Documentación

**Prompt:** el de arriba (etapa 5: "docs").

**Qué generó la IA:**

| Archivo | Contenido |
|---|---|
| `README.md` | Requisitos, instalación con `requirements.txt`, cómo correr con `uvicorn turnos.main:app --reload`, tabla con las URLs de las pantallas (`/kiosko`, `/operador`, `/pantalla`, más `/` y `/docs`), uso desde otros dispositivos de la red, variables de entorno, pruebas y estructura del proyecto. |
| `docs/arquitectura.md` | El sistema como cliente-servidor (diagrama de despliegue), por qué HTTP + WebSocket, la arquitectura hexagonal con su tabla de puertos y adaptadores, el composition root y las pruebas de arquitectura. Para cada patrón GoF: el problema que resuelve, la solución y los archivos. Tabla "polimorfismo en lugar de if/elif", cómo cruza el evento del hilo al event loop, concurrencia, decisiones y alternativas, limitaciones conocidas, la API y las pruebas. |
| `docs/uml/diagrama_clases.md` | Diagrama de clases en Mermaid agrupado por capa (`namespace` Dominio / Aplicación / Infraestructura), con los cinco patrones marcados y una tabla de lectura. |
| `docs/uml/secuencia_solicitar_turno.md` | Diagrama de secuencia en Mermaid de "solicitar turno → notificación a la pantalla", con los participantes agrupados por capa, y su lectura paso a paso. |

**Verificación:**

- Todos los bloques Mermaid (clases, secuencia y despliegue) se validaron con `mermaid.parse` de Mermaid 11.17. Antes se comprobó que el validador sí rechaza un diagrama con errores.
- Las instrucciones del README se probaron desde cero: copia limpia del proyecto, venv nuevo con Python 3.12, `pip install -r requirements.txt` y `pytest` → `131 passed`.

**Resultado final:** `131 passed`. Un commit por etapa (5 en total).

---

## Resumen

| Etapa | Commit | Pruebas acumuladas |
|---|---|---|
| 1. Dominio | `Etapa 1: dominio con patrones State, Strategy y Factory Method + pruebas` | 64 |
| 2. Aplicación | `Etapa 2: casos de uso, Facade ServicioTurnos y Observer + pruebas` | 91 |
| 3. SQLite | `Etapa 3: adaptador SQLiteTurnoRepository + pruebas de contrato` | 109 |
| 4. FastAPI + WebSocket + HTML | `Etapa 4: API FastAPI, WebSocket en tiempo real y pantallas HTML` | 131 |
| 5. Documentación | `Etapa 5: documentación, diagramas UML y README` | 131 |

**Revisión humana recomendada:** probar las tres pantallas en un navegador real, porque la IA verificó el HTML y el JavaScript con pruebas automáticas y con `node --check`, pero no las vio dibujadas. También conviene revisar que las explicaciones de `arquitectura.md` coincidan con lo visto en clase.
