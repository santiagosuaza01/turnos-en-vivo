# Arquitectura de Turnos en vivo

Documento técnico del proyecto final de **Arquitectura Cliente-Servidor**. Explica cómo está organizado el sistema, por qué, y qué problema resuelve cada patrón.

- Diagrama de clases: [uml/diagrama_clases.md](uml/diagrama_clases.md)
- Diagrama de secuencia "solicitar turno → pantalla": [uml/secuencia_solicitar_turno.md](uml/secuencia_solicitar_turno.md)

---

## 1. El sistema como cliente-servidor

Un negocio (barbería, consultorio) entrega turnos. Hay **tres clientes web** y **un servidor**:

| Cliente | Rol | Cómo habla con el servidor |
|---|---|---|
| Kiosko (`/kiosko`) | El cliente elige el tipo de atención y recibe su número | HTTP `POST /api/turnos` + WebSocket (contador de espera) |
| Panel de operador (`/operador`) | Llama al siguiente, marca atendido o cancela | HTTP `POST` + WebSocket (listas en vivo) |
| Pantalla pública (`/pantalla`) | Muestra el turno llamado y la cola en una TV | Solo WebSocket (recibe, no envía) |

```mermaid
flowchart LR
    subgraph Red local
        K[Kiosko<br/>navegador]
        O[Operador<br/>navegador]
        P[Pantalla TV<br/>navegador]
    end
    subgraph Servidor["Servidor (mi computador) · uvicorn + FastAPI"]
        API[API REST<br/>/api/...]
        WS[WebSocket<br/>/ws]
        N[Núcleo<br/>dominio + aplicación]
        DB[(SQLite<br/>turnos.db)]
    end
    K -- "HTTP: pedir turno" --> API
    O -- "HTTP: llamar, atender, cancelar" --> API
    API --> N
    N --> DB
    N -- "evento" --> WS
    WS -- "push en tiempo real" --> K
    WS -- "push en tiempo real" --> O
    WS -- "push en tiempo real" --> P
```

**Por qué dos protocolos.** Las órdenes (pedir, llamar, atender, cancelar) son petición-respuesta: el cliente necesita saber si funcionaron, y para eso sirve HTTP. Los cambios de la cola, en cambio, ocurren por acciones de *otros* clientes, y el servidor tiene que **empujarlos** sin que nadie los pida. Para eso sirve el WebSocket, una conexión persistente y bidireccional. Hacer *polling* (preguntar cada segundo) daría retrasos y tráfico inútil.

**Cada mensaje lleva la cola completa.** Cada evento trae la foto completa de la cola (`en_espera`, `en_atencion`), no solo lo que cambió. Así una pantalla que se reconecta o pierde un mensaje queda bien con el siguiente, y el código de los clientes se reduce a "redibujar con lo que llegó". El costo es un mensaje algo más grande, algo irrelevante con decenas de turnos.

---

## 2. Arquitectura hexagonal (puertos y adaptadores)

```
turnos/
├── domain/          ← núcleo: entidades, patrones y PUERTOS. Solo librería estándar.
├── application/     ← casos de uso + Facade ServicioTurnos. Solo depende de domain/.
├── infrastructure/  ← adaptadores: SQLite, WebSocket, consola, API FastAPI.
└── main.py          ← composition root: el único lugar donde se conectan las piezas.
```

**Regla de dependencias.** Las importaciones solo apuntan hacia adentro:

```
infrastructure ──▶ application ──▶ domain
       └──────────────────────────────▲
```

El dominio no sabe que existen FastAPI, SQLite ni los WebSocket. Cuando necesita algo del exterior (guardar un turno, avisar de un cambio), **define una interfaz** (un *puerto*) y la infraestructura la implementa (un *adaptador*). Esto es inversión de dependencias: el núcleo manda y los detalles técnicos obedecen.

### Puertos y adaptadores

| Puerto (definido en `domain/puertos.py`) | Dirección | Adaptadores |
|---|---|---|
| `TurnoRepository` | Salida (persistencia) | `SQLiteTurnoRepository` (producción); `RepositorioEnMemoria` (pruebas) |
| `Notificador` | Salida (avisos) | `WebSocketNotificador`, `NotificadorConsola`, `DifusorEventos` (reparte a varios); `NotificadorEspia` (pruebas) |
| `ServicioTurnos` (Facade) | Entrada | `api.py` (HTTP + WebSocket con FastAPI) |

### Composition root

`turnos/main.py` es el único archivo que hace `SQLiteTurnoRepository(...)`, `WebSocketNotificador()`, `RegistroFabricas([...])`, etc. Las demás clases reciben sus colaboradores por el constructor. Incluso el Facade recibe sus casos de uso ya construidos. Por eso:

- Cambiar SQLite por PostgreSQL = escribir otro adaptador de `TurnoRepository` y cambiar **una línea** de `main.py`.
- Cambiar la política de la cola = `TURNOS_ESTRATEGIA=llegada`.
- Las pruebas arman el mismo núcleo con dobles en memoria (`tests/dobles.py::armar_servicio`).

### Las reglas se verifican con pruebas

`tests/test_arquitectura.py` analiza el código fuente con `ast` y **falla** si:

- algún archivo de `domain/` importa algo que no sea la librería estándar o el propio dominio;
- algún archivo de `application/` importa algo distinto de la librería estándar, `domain/` o `application/`;
- en `domain/` o `application/` aparece una cadena `if/elif`, un `match/case`, `isinstance`/`issubclass`, una comparación con `type(...)` o una comparación con nombres de estado o tipo (`"ESPERANDO"`, `"GENERAL"`…).

Además hay una prueba que comprueba que el detector sí encuentra esas infracciones en un archivo de ejemplo.

---

## 3. Patrones de diseño (GoF)

Cada patrón resuelve un problema concreto de este dominio, no está puesto "por cumplir".

### 3.1 State — ciclo de vida del turno

**Problema.** Un turno se comporta distinto según su estado: uno atendido no se puede volver a llamar y uno en espera no se puede "atender". Sin State, cada operación tendría un `if estado == ... elif ...`, y agregar un estado obligaría a revisar todos esos bloques.

**Solución.** `EstadoTurno` (abstracta) define `llamar`, `atender` y `cancelar`, y **por defecto todas lanzan `TransicionInvalida`**. Cada estado concreto sobrescribe solo lo que permite:

| Estado | `llamar` | `atender` | `cancelar` |
|---|---|---|---|
| `Esperando` | → `Llamado` | ✗ | → `Cancelado` |
| `Llamado` | ✗ | → `Atendido` | → `Cancelado` |
| `Atendido` (final) | ✗ | ✗ | ✗ |
| `Cancelado` (final) | ✗ | ✗ | ✗ |

`Turno.atender(ahora)` no decide nada: hace `self._estado.atender(self, ahora)`. Los estados también responden preguntas (`en_espera`, `en_atencion`, `es_final`), así la `Cola` filtra preguntándole al estado en lugar de comparar nombres. Para leer de la base, `estado_desde_nombre` busca en una tabla `nombre → clase`.

*Archivos:* `domain/estados.py`, `domain/turno.py`. *Pruebas:* `tests/test_estados.py`.

### 3.2 Strategy — orden de la cola

**Problema.** El negocio puede querer atender estrictamente por llegada o dar prelación a los preferenciales, y esa política puede cambiar sin tocar la cola.

**Solución.** `EstrategiaOrden.ordenar(turnos)` con dos implementaciones: `PorLlegada` (FIFO) y `ConPrioridad` (mayor prioridad primero; a igual prioridad, por llegada). La `Cola` **recibe la estrategia en su constructor** y le delega el orden. El composition root decide cuál usar.

*Archivos:* `domain/estrategias.py`, `domain/cola.py`. *Pruebas:* `tests/test_cola.py`, que incluye una estrategia escrita dentro de la prueba para demostrar que la `Cola` acepta cualquiera.

### 3.3 Factory Method + registro — tipos de turno

**Problema.** Cada tipo de turno tiene su prefijo (`G`, `P`, `C`) y su prioridad. Un `if tipo == "GENERAL" ... elif ...` obligaría a modificar código existente por cada tipo nuevo, lo que viola el principio abierto/cerrado (OCP).

**Solución.** `CreadorTurno` (abstracta) declara el *factory method* `crear_turno(codigo, secuencia, ahora)` y la operación `emitir(secuencia, ahora)`, que arma el código `"G-001"` y llama al factory method. Las subclases `CreadorTurnoGeneral`, `CreadorTurnoPreferencial` y `CreadorTurnoCita` deciden cómo construir su turno. `RegistroFabricas` las indexa por tipo y rechaza tipos o prefijos repetidos.

**Agregar un tipo nuevo** (por ejemplo, "Domicilio" con prefijo `D`):

1. Escribir `class CreadorTurnoDomicilio(CreadorTurno)` con `tipo`, `prefijo`, `etiqueta` y `crear_turno`.
2. Agregarlo a la lista de `RegistroFabricas([...])` en `main.py`.

No se modifica ninguna otra línea: el kiosko dibuja sus botones desde `GET /api/tipos` y los colores del CSS tienen un valor por defecto para tipos desconocidos. `tests/test_fabricas.py::test_agregar_un_tipo_nuevo_sin_modificar_codigo_existente` lo demuestra.

*Archivos:* `domain/fabricas.py`.

### 3.4 Observer — tiempo real

**Problema.** Cuando cambia la cola, varias pantallas deben enterarse. Los casos de uso no deberían saber cuántas pantallas hay ni cómo se les habla.

**Solución.**

- **Sujeto:** los casos de uso (`CasoDeUsoQueNotifica`). Después de guardar cada cambio publican un `EventoTurno(tipo, turno, cola)` en el puerto `Notificador`.
- **Observadores:** `WebSocketNotificador` (difunde a todos los navegadores conectados) y `NotificadorConsola` (escribe en el log).
- **`DifusorEventos`:** también es un `Notificador`. Guarda la lista de observadores (`suscribir`/`desuscribir`) y reparte cada evento entre ellos. Si un observador falla, los demás reciben el evento igual y el turno no se pierde.

Los clientes del WebSocket también se suscriben dinámicamente: cada navegador que abre `/ws` queda registrado y se descarta cuando se va.

*Archivos:* `domain/puertos.py`, `domain/eventos.py`, `application/casos_uso.py`, `application/difusor.py`, `infrastructure/websocket_notificador.py`, `infrastructure/notificador_consola.py`.

### 3.5 Facade — `ServicioTurnos`

**Problema.** La API necesitaría conocer y coordinar seis casos de uso, la cola, la estrategia y las fábricas.

**Solución.** `ServicioTurnos` ofrece `solicitar_turno`, `llamar_siguiente`, `atender`, `cancelar`, `estado_cola` y `tipos_disponibles`. La API **solo** conoce esta clase, y cada petición HTTP es **una sola** llamada al Facade. Además, el Facade serializa las operaciones con un `RLock` (ver §5).

`solicitar_turno` devuelve un `TicketEmitido` (el turno y `turnos_antes`). El caso de uso calcula la posición con la misma foto de la cola que envía a las pantallas, dentro del candado, así que el ticket y la pantalla nunca se contradicen.

*Archivo:* `application/servicio.py`.

### 3.6 Otros patrones presentes

- **Template Method:** `TransicionDeTurno.ejecutar` = buscar → `_aplicar` → guardar → notificar. `AtenderTurno` y `CancelarTurno` solo implementan `_aplicar`.
- **Repository:** `TurnoRepository` esconde la persistencia detrás de una interfaz de colección.
- **Inyección de dependencias:** todo se recibe por constructor y se arma en `main.py`.

### 3.7 Polimorfismo en lugar de `if/elif` sobre tipo o estado

| Decisión | Cómo se resuelve |
|---|---|
| ¿Esta transición es válida? | Método del estado actual (State) |
| ¿El turno está en espera o en atención? | Atributo que responde cada estado |
| ¿Qué fábrica usar para este tipo? | Búsqueda en el diccionario de `RegistroFabricas` |
| ¿En qué orden atender? | Objeto `EstrategiaOrden` inyectado |
| ¿Atender o cancelar? | Subclase de `TransicionDeTurno` (Template Method) |
| Estado leído de la BD | Tabla `nombre → clase` en `estado_desde_nombre` |
| Excepción → código HTTP | Diccionario `CODIGOS_HTTP`; Starlette elige por la jerarquía de clases |
| Estrategia por configuración | Diccionario `ESTRATEGIAS` en `main.py` |
| Reacción de la pantalla a un evento (JS) | Objeto `reacciones = { turno_llamado: anunciar }` |

---

## 4. Tiempo real: de un hilo al event loop

FastAPI ejecuta las rutas síncronas (`def`) en un *pool* de hilos, mientras que los WebSocket viven en el *event loop* de asyncio. Los casos de uso son síncronos (SQLite también lo es), así que `notificar` se llama desde un hilo que **no** es el del event loop. Enviar desde ahí directamente no es seguro.

`WebSocketNotificador` resuelve el cruce así:

1. `notificar(evento)` serializa el evento a JSON **en ese momento**, de modo que la foto corresponde exactamente a ese cambio.
2. Lo pasa al event loop con `loop.call_soon_threadsafe(...)`, que es seguro desde cualquier hilo y no bloquea al caso de uso.
3. Allá entra en una `asyncio.Queue`. Un **único despachador** la consume y envía cada mensaje a todos los clientes, **en orden**. Si hubiera una tarea por mensaje, dos envíos podrían entrelazarse y una pantalla podría quedar mostrando una foto vieja.
4. Cuando una pantalla se conecta, su mensaje de bienvenida (`estado_inicial`) pasa por la misma cola, así nunca queda "adelantado" respecto a los eventos.
5. Si un cliente falla al recibir, se descarta. Los navegadores se reconectan solos (`comun.js`, espera creciente de 0,5 s a 8 s).
6. Si una pantalla se desconecta antes de recibir su `estado_inicial`, ya no queda registrada: mientras espera su bienvenida está en un conjunto aparte (`_por_saludar`) del que `desconectar` también la saca.
7. Si lo que falla es armar el estado inicial (un error del servidor, no del cliente), el error queda en el log y la conexión se cierra con el código 1011. Así el navegador se reconecta solo, en vez de quedar mostrando "En vivo" sin recibir nada.

El despachador arranca y se detiene con el *lifespan* de FastAPI.

---

## 5. Concurrencia y consistencia

- **Números únicos:** dos kioskos que piden turno al mismo tiempo no pueden recibir el mismo número. El Facade serializa las operaciones con un `RLock`, la tabla tiene `UNIQUE (tipo, fecha, secuencia)` como segunda barrera, y hay pruebas con 50 y 20 hilos simultáneos.
- **SQLite entre hilos:** hay una sola conexión con `check_same_thread=False`, protegida por su propio `Lock`.
- **Numeración diaria:** el consecutivo se calcula por tipo y fecha, así que cada día se empieza en `G-001`.
- **Errores de negocio → HTTP:** `TurnoNoEncontrado` → 404; `TransicionInvalida` y `ColaVacia` → 409; `TipoTurnoDesconocido` y `DatoInvalido` → 422.

---

## 6. Decisiones y limitaciones conocidas

| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| Casos de uso síncronos + hilos | Todo `async` | SQLite (`sqlite3`) es síncrono. Hacer `async` el dominio lo ataría a asyncio sin ganar nada con esta carga. |
| Cola completa en cada evento | Enviar solo el cambio | Clientes más simples y tolerantes a mensajes perdidos. |
| Candado en el Facade | Transacciones `BEGIN IMMEDIATE` | Más simple y suficiente con un solo proceso. |
| Estado actual en una sola fila por turno | Guardar el historial de eventos | El enunciado no pide historial. Se podría agregar como un tercer observador. |

**Limitaciones:**

- **Un solo proceso.** Los clientes WebSocket se guardan en memoria. Para correr varias instancias del servidor habría que agregar otro adaptador de `Notificador` que publique en un *broker* (por ejemplo Redis pub/sub). El núcleo no cambiaría.
- **Inanición con `ConPrioridad`.** Si llegan preferenciales sin parar, los generales esperan indefinidamente. Una mejora natural sería una tercera estrategia, por ejemplo "un general cada N preferenciales", que se agregaría sin tocar la `Cola`.
- **Sin autenticación.** Cualquiera en la red puede abrir `/operador`. Para un uso real habría que proteger esas rutas.

---

## 7. API

| Método | Ruta | Cuerpo | Respuesta |
|---|---|---|---|
| GET | `/api/tipos` | — | `[{tipo, prefijo, etiqueta, descripcion}]` |
| GET | `/api/cola` | — | `{estrategia, en_espera: [...], en_atencion: [...]}` |
| POST | `/api/turnos` | `{"tipo": "GENERAL"}` | 201 · turno + `turnos_antes` |
| POST | `/api/turnos/siguiente` | `{"puesto": "Silla 1"}` | turno llamado · 409 si la cola está vacía |
| POST | `/api/turnos/{id}/atender` | — | turno · 404 / 409 |
| POST | `/api/turnos/{id}/cancelar` | — | turno · 404 / 409 |
| WS | `/ws` | — | `{evento, turno, cola}`; el primero es `estado_inicial` |

La documentación interactiva (Swagger) está en `/docs`.

Eventos del WebSocket: `estado_inicial`, `turno_solicitado`, `turno_llamado`, `turno_atendido`, `turno_cancelado`.

---

## 8. Pruebas

| Archivo | Qué cubre |
|---|---|
| `test_estados.py` | Todas las transiciones válidas e inválidas del State |
| `test_fabricas.py` | Códigos por tipo, registro, tipo nuevo sin modificar código |
| `test_cola.py` | Las dos estrategias, una estrategia propia inyectada, la foto de la cola |
| `test_servicio.py` | Casos de uso vía Facade, notificaciones, concurrencia, varios observadores |
| `test_repositorio.py` | Contrato del puerto contra memoria y SQLite, persistencia, integración |
| `test_websocket_notificador.py` | Orden de los mensajes entre hilos, clientes caídos |
| `test_api.py` | REST, errores HTTP y WebSocket de punta a punta sobre el composition root real |
| `test_arquitectura.py` | Reglas de dependencia entre capas y ausencia de `if/elif` sobre tipo o estado |

Se ejecutan con `pytest`.
