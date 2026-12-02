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

## Auditoría

Después de la etapa 5, Santiago le pidió a la IA que actuara como revisor estricto de arquitectura y auditara todo el código contra un checklist propio. **Todos los problemas de la tabla se detectaron en esta auditoría con el checklist de Santiago**, no durante las etapas 1 a 5.

**Prompt:**

```text
Actúa como revisor estricto de arquitectura y audita TODO el código de este proyecto contra esta lista:
1. ¿domain/ importa algo de application/, infrastructure/ o librerías externas?
2. ¿Hay if/elif/match sobre tipo de turno o estado (viola OCP/LSP)?
3. ¿Turno modifica su estado directamente en vez de delegar en el objeto State?
4. ¿Alguna clase crea sus dependencias en vez de recibirlas (viola DIP)? ¿Fuera de main.py?
5. ¿Algún caso de uso o la Facade tiene más de una responsabilidad (SRP)?
6. ¿La API FastAPI contiene lógica de negocio que debería estar en dominio/aplicación?
7. ¿El WebSocket maneja desconexiones de clientes sin romperse?
8. ¿Los tests cubren transiciones inválidas, ambas estrategias y las tres fábricas?
9. ¿El UML coincide con las clases reales?
Para CADA problema real encontrado: corrígelo, corre los tests y agrega una sección "Auditoría"
a docs/bitacora_ia.md con una tabla: # | Qué había generado la IA | Problema | Principio violado |
Corrección aplicada | Archivo. Indica que fue detectado en la auditoría con el checklist de
Santiago. No inventes problemas: si un punto está bien, dilo en un resumen final.
Haz commit "auditoría arquitectónica" y luego git push.
```

**Método:** se leyó todo el código (Python, JavaScript y CSS), las pruebas y los diagramas. Antes de corregir, cada problema de código se reprodujo con un script y después se escribió una prueba de regresión. Se comprobó que esa prueba **falla con el código original** y pasa con la corrección.

### Problemas encontrados y corregidos

| # | Qué había generado la IA | Problema | Principio violado | Corrección aplicada | Archivo |
|---|---|---|---|---|---|
| 1 | *(Punto 6, etapa 4)* La ruta `POST /api/turnos` llamaba a `servicio.solicitar_turno(tipo)` y después a `servicio.estado_cola().posicion_de(turno.id)` para armar `turnos_antes`. | La API componía lógica de aplicación con **dos** llamadas al Facade, cada una con su propio candado. Si un operador llamaba ese turno entre ambas, el kiosko recibía `turnos_antes = null` y mostraba "¡Usted es el siguiente!" a alguien que ya había sido llamado. Se reprodujo en 7 de 300 peticiones con un operador llamando en paralelo. | Arquitectura hexagonal y SRP: el adaptador de entrada solo debe traducir HTTP ↔ Facade; la lógica va en la aplicación. Además, el caso de uso no era atómico. | `SolicitarTurno` devuelve un `TicketEmitido(turno, turnos_antes)`, con la posición tomada de la **misma** `EstadoCola` que se envía a las pantallas y dentro del candado. El Facade lo expone y la API solo lo serializa (`ticket_a_dict`): una petición = una llamada al Facade. Pruebas: 200 tickets con un operador en paralelo, ninguno sin posición; el `turnos_antes` coincide con la foto del evento. | `turnos/application/casos_uso.py`, `turnos/application/servicio.py`, `turnos/infrastructure/api.py`, `turnos/infrastructure/serializadores.py`, `tests/test_api.py`, `tests/test_servicio.py` |
| 2 | *(Punto 7, etapa 4)* `WebSocketNotificador._dar_bienvenida` agregaba la pantalla a `_clientes` después de enviarle el `estado_inicial`. | Si la pantalla se desconectaba mientras esperaba su bienvenida, `desconectar()` corría primero (todavía no había nada que quitar) y la bienvenida la registraba después: un **cliente zombi**. Si el transporte lanza error al enviarle, el zombi recién se limpia en la siguiente difusión. Si el envío se pierde en silencio, no se limpia nunca y `conectados` da un número falso. | Observer: la desuscripción de un observador debe ser definitiva. Había una condición de carrera en el registro de observadores. | Conjunto `_por_saludar`: `conectar` agrega a la pantalla, `desconectar` la saca de los dos conjuntos y la bienvenida solo la registra si sigue ahí antes y después de enviar. Prueba: una pantalla que se va durante su bienvenida no queda registrada ni recibe eventos. | `turnos/infrastructure/websocket_notificador.py`, `tests/test_websocket_notificador.py` |
| 3 | *(Punto 7, etapa 4)* En la bienvenida: `except Exception: return  # se desconectó antes de recibir nada`. | Cualquier error se tomaba como una desconexión del cliente, incluso un error del servidor al armar el estado inicial (por ejemplo, SQLite bloqueada). El socket quedaba abierto pero sin registrar: la pantalla decía "En vivo" y nunca se actualizaba, y como la conexión seguía abierta, el navegador no se reconectaba. El error tampoco quedaba en el log. | Fallar de forma visible (*fail-fast*): no silenciar errores ni confundir su causa. | Se separan los dos casos. Si falla el estado inicial, el error va al log y se cierra el socket con el código 1011 para que `comun.js` se reconecte solo. Si falla el envío, se trata como desconexión. Prueba con un estado inicial que lanza una excepción. | `turnos/infrastructure/websocket_notificador.py`, `tests/test_websocket_notificador.py` |
| 4 | *(Punto 9, etapa 5)* Diagrama de clases en Mermaid. | No incluía la funcionalidad de tipos de turno agregada en la etapa 4: faltaban la clase `ListarTiposDeTurno`, la dependencia `ServicioTurnos → ListarTiposDeTurno` (el Facade recibe seis casos de uso y el diagrama mostraba cinco) y la ruta `GET /api/tipos` en la API. | Consistencia entre modelo y código: el UML debe describir el sistema real. | Se agregaron la clase, sus relaciones con el Facade y con `RegistroFabricas`, y la ruta. También se agregó `TicketEmitido` (corrección 1). | `docs/uml/diagrama_clases.md` |
| 5 | *(Punto 9, etapa 5)* Diagrama de clases en Mermaid. | Faltaban relaciones y miembros que otras clases sí usan. No se veía la relación de vuelta del State (los estados llaman a `Turno._cambiar_estado` y `_asignar_puesto`) ni quién inyecta la estrategia en la `Cola` (`ConsultarEstadoCola`). También faltaban `Turno.en_espera/en_atencion/es_final` (los usa la `Cola`), `asignar_id`, `CreadorTurno.descripcion`, `WebSocketNotificador.iniciar/detener`, `SQLiteTurnoRepository.cerrar`, la firma real de `crear_aplicacion` y los enums `Prioridad` y `TipoEvento`. | Consistencia entre modelo y código. | Se agregaron esas relaciones, miembros y enums. | `docs/uml/diagrama_clases.md` |
| 6 | *(Punto 9, etapa 5)* Diagrama de secuencia "solicitar turno → pantalla" y su lectura. | (a) El bloque `par` indicaba que los dos observadores se notifican **en paralelo**, pero `DifusorEventos.notificar` los recorre con un `for`, uno tras otro. (b) La "Lectura del diagrama" citaba números de paso que no coincidían con el `autonumber` desde el paso 4 (decía "Factory Method, pasos 4–8" cuando eran 4–10, y así hasta el final). (c) No mostraba la segunda consulta que hacía la API para `turnos_antes`. | Consistencia entre modelo y código. | Notificaciones secuenciales con una nota explicativa, el paso nuevo donde el caso de uso calcula `turnos_antes` (paso 24) y la lectura renumerada. Los tres bloques Mermaid del proyecto se validaron con `mermaid.parse` (Mermaid 11.17.2), comprobando antes que el validador sí rechaza un diagrama roto. | `docs/uml/secuencia_solicitar_turno.md` |

También se actualizaron `docs/arquitectura.md` (§3.5 Facade y §4 tiempo real) y el número de pruebas del `README.md`.

### Puntos del checklist sin problemas

| Punto | Veredicto | Evidencia |
|---|---|---|
| 1. `domain/` sin dependencias indebidas | ✔ Correcto | Solo importa la librería estándar y el propio `turnos.domain`. Lo hace cumplir `tests/test_arquitectura.py` con `ast`. |
| 2. Sin `if/elif/match` sobre tipo o estado | ✔ Correcto | `domain/` y `application/` los vigila `test_arquitectura.py`. En `infrastructure/` y en el JavaScript se revisaron a mano: los `if` que hay son sobre `id is None`, cola vacía, conexión, etc., nunca sobre tipo o estado. El CSS asigna colores con selectores `[data-tipo=...]` y tiene un valor por defecto, así que un tipo nuevo no rompe nada. |
| 3. `Turno` delega en el State | ✔ Correcto | `llamar`, `atender` y `cancelar` solo hacen `self._estado.<acción>(self, ...)`. `_estado` cambia únicamente en el constructor y en `_cambiar_estado`, que solo llaman los estados. |
| 4. Inversión de dependencias | ✔ Correcto | Fuera de `main.py` nadie construye repositorios, notificadores, fábricas, estrategias, casos de uso ni el reloj. Lo que sí se crea adentro son detalles propios de cada clase (el `RLock` del Facade, la conexión `sqlite3` del adaptador SQLite, la cola de asyncio del notificador) o valores del dominio (`Cola`, `EventoTurno`, el siguiente estado). |
| 5. SRP en casos de uso y Facade | ✔ Correcto | Cada caso de uso cumple una sola intención. El Facade delega y además marca el límite de consistencia con el candado, que es parte de su función como servicio de aplicación y es una decisión documentada (`arquitectura.md` §6), no una segunda responsabilidad. `ConsultarEstadoCola` expone `cola()` y `ejecutar()`, pero ambos sirven a lo mismo: armar la cola. |
| 8. Cobertura de pruebas | ✔ Correcto | Las 8 transiciones inválidas (las 12 combinaciones estado × acción menos las 4 válidas) están en `test_estados.py`, además de los 409 por HTTP. Ambas estrategias se prueban en dominio, aplicación y API. Las tres fábricas están parametrizadas en `test_fabricas.py`. |

Los puntos 6, 7 y 9 tenían problemas reales (tabla anterior).

**Resultado:** `135 passed` (131 anteriores, ajustadas al nuevo `TicketEmitido`, más 4 de regresión), estable en 5 corridas seguidas. Además se hizo una prueba de humo con `uvicorn` real: ticket por HTTP con `turnos_antes`, evento recibido por un cliente WebSocket real y un corte abrupto de otra pantalla sin afectar al servidor.

---

## Resumen

| Etapa | Commit | Pruebas acumuladas |
|---|---|---|
| 1. Dominio | `Etapa 1: dominio con patrones State, Strategy y Factory Method + pruebas` | 64 |
| 2. Aplicación | `Etapa 2: casos de uso, Facade ServicioTurnos y Observer + pruebas` | 91 |
| 3. SQLite | `Etapa 3: adaptador SQLiteTurnoRepository + pruebas de contrato` | 109 |
| 4. FastAPI + WebSocket + HTML | `Etapa 4: API FastAPI, WebSocket en tiempo real y pantallas HTML` | 131 |
| 5. Documentación | `Etapa 5: documentación, diagramas UML y README` | 131 |
| Auditoría (checklist de Santiago) | `auditoría arquitectónica` | 135 |

**Revisión humana recomendada:** probar las tres pantallas en un navegador real, porque la IA verificó el HTML y el JavaScript con pruebas automáticas y con `node --check`, pero no las vio dibujadas. También conviene revisar que las explicaciones de `arquitectura.md` coincidan con lo visto en clase.
