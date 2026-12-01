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
