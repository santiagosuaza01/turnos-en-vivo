# Diagrama de clases — capas y patrones

Las clases están agrupadas por capa de la arquitectura hexagonal. Las flechas de dependencia siempre apuntan hacia el dominio:
**infraestructura → aplicación → dominio**. Los puertos (`TurnoRepository`, `Notificador`) los define el dominio y los implementa la infraestructura.

Notación: `<|--` herencia, `<|..` implementa (interfaz), `-->` asociación/usa, `o--` agregación, `..>` crea/depende.

```mermaid
classDiagram
direction LR

namespace Dominio {
    class Turno {
        -_estado EstadoTurno
        +id int
        +codigo str
        +tipo str
        +prioridad int
        +puesto str
        +en_espera bool
        +en_atencion bool
        +es_final bool
        +asignar_id(turno_id)
        +llamar(puesto, ahora)
        +atender(ahora)
        +cancelar(ahora)
        ~_cambiar_estado(nuevo, ahora)
        ~_asignar_puesto(puesto)
    }
    class Prioridad {
        <<enumeration>>
        NORMAL
        ALTA
    }
    class EstadoTurno {
        <<abstract>>
        +nombre str
        +en_espera bool
        +en_atencion bool
        +es_final bool
        +llamar(turno, puesto, ahora)
        +atender(turno, ahora)
        +cancelar(turno, ahora)
    }
    class Esperando
    class Llamado
    class Atendido
    class Cancelado

    class EstrategiaOrden {
        <<abstract>>
        +nombre str
        +descripcion str
        +ordenar(turnos) list~Turno~
    }
    class PorLlegada
    class ConPrioridad
    class Cola {
        -_estrategia EstrategiaOrden
        +en_espera() list~Turno~
        +en_atencion() list~Turno~
        +siguiente() Turno
        +instantanea() EstadoCola
    }
    class EstadoCola {
        <<dataclass>>
        +en_espera tuple
        +en_atencion tuple
        +estrategia str
        +posicion_de(turno_id) int
    }

    class CreadorTurno {
        <<abstract>>
        +tipo str
        +prefijo str
        +etiqueta str
        +descripcion str
        +emitir(secuencia, ahora) Turno
        +codigo_para(secuencia) str
        +crear_turno(codigo, secuencia, ahora)* Turno
    }
    class CreadorTurnoGeneral
    class CreadorTurnoPreferencial
    class CreadorTurnoCita
    class RegistroFabricas {
        +registrar(creador)
        +obtener(tipo) CreadorTurno
        +creadores() list~CreadorTurno~
    }

    class TipoEvento {
        <<enumeration>>
        TURNO_SOLICITADO
        TURNO_LLAMADO
        TURNO_ATENDIDO
        TURNO_CANCELADO
    }
    class EventoTurno {
        <<dataclass>>
        +tipo TipoEvento
        +turno Turno
        +cola EstadoCola
    }
    class TurnoRepository {
        <<interface>>
        +guardar(turno) Turno
        +obtener(turno_id) Turno
        +listar_activos() list~Turno~
        +siguiente_secuencia(tipo, fecha) int
    }
    class Notificador {
        <<interface>>
        +notificar(evento)
    }
}

namespace Aplicacion {
    class ServicioTurnos {
        <<Facade>>
        -_candado RLock
        +solicitar_turno(tipo) TicketEmitido
        +llamar_siguiente(puesto) Turno
        +atender(turno_id) Turno
        +cancelar(turno_id) Turno
        +estado_cola() EstadoCola
        +tipos_disponibles() list
    }
    class CasoDeUsoQueNotifica {
        <<abstract>>
        #_guardar_y_notificar(turno, tipo) EventoTurno
    }
    class SolicitarTurno {
        +ejecutar(tipo) TicketEmitido
    }
    class TicketEmitido {
        <<dataclass>>
        +turno Turno
        +turnos_antes int
    }
    class LlamarSiguiente {
        +ejecutar(puesto) Turno
    }
    class TransicionDeTurno {
        <<abstract>>
        +ejecutar(turno_id) Turno
        #_aplicar(turno, ahora)*
    }
    class AtenderTurno
    class CancelarTurno
    class ConsultarEstadoCola {
        +cola() Cola
        +ejecutar() EstadoCola
    }
    class ListarTiposDeTurno {
        +ejecutar() list~CreadorTurno~
    }
    class DifusorEventos {
        +suscribir(observador)
        +desuscribir(observador)
        +notificar(evento)
    }
}

namespace Infraestructura {
    class SQLiteTurnoRepository {
        -_conexion Connection
        +guardar(turno) Turno
        +obtener(turno_id) Turno
        +listar_activos() list~Turno~
        +siguiente_secuencia(tipo, fecha) int
        +cerrar()
    }
    class WebSocketNotificador {
        -_clientes set
        -_por_saludar set
        -_pendientes Queue
        +iniciar()
        +detener()
        +conectar(websocket, instantanea)
        +desconectar(websocket)
        +notificar(evento)
        +difundir(mensaje)
    }
    class NotificadorConsola {
        +notificar(evento)
    }
    class API_FastAPI {
        <<adaptador de entrada>>
        +GET /api/tipos
        +POST /api/turnos
        +POST /api/turnos/siguiente
        +POST /api/turnos/id/atender
        +POST /api/turnos/id/cancelar
        +GET /api/cola
        +WS /ws
    }
    class main {
        <<composition root>>
        +crear_aplicacion(ruta_db, estrategia) FastAPI
        +crear_estrategia(nombre) EstrategiaOrden
    }
}

%% STATE
Turno --> EstadoTurno : delega en su estado (State)
EstadoTurno ..> Turno : _cambiar_estado y _asignar_puesto
Turno --> Prioridad
EstadoTurno <|-- Esperando
EstadoTurno <|-- Llamado
EstadoTurno <|-- Atendido
EstadoTurno <|-- Cancelado

%% STRATEGY
Cola --> EstrategiaOrden : inyectada (Strategy)
EstrategiaOrden <|-- PorLlegada
EstrategiaOrden <|-- ConPrioridad
Cola ..> EstadoCola : crea
Cola o-- Turno

%% FACTORY METHOD
CreadorTurno <|-- CreadorTurnoGeneral
CreadorTurno <|-- CreadorTurnoPreferencial
CreadorTurno <|-- CreadorTurnoCita
CreadorTurno ..> Turno : crea (Factory Method)
CreadorTurno ..> Prioridad : decide
RegistroFabricas o-- CreadorTurno : tipo a fabrica

%% OBSERVER
EventoTurno --> TipoEvento
EventoTurno --> Turno
EventoTurno --> EstadoCola
CasoDeUsoQueNotifica --> Notificador : notifica cada cambio (Observer)
CasoDeUsoQueNotifica --> TurnoRepository
Notificador <|.. DifusorEventos
Notificador <|.. WebSocketNotificador
Notificador <|.. NotificadorConsola
DifusorEventos o-- Notificador : observadores

%% CASOS DE USO
CasoDeUsoQueNotifica <|-- SolicitarTurno
CasoDeUsoQueNotifica <|-- LlamarSiguiente
CasoDeUsoQueNotifica <|-- TransicionDeTurno
TransicionDeTurno <|-- AtenderTurno
TransicionDeTurno <|-- CancelarTurno
SolicitarTurno --> RegistroFabricas
SolicitarTurno ..> TicketEmitido : devuelve
ListarTiposDeTurno --> RegistroFabricas
CasoDeUsoQueNotifica --> ConsultarEstadoCola
ConsultarEstadoCola ..> Cola : arma
ConsultarEstadoCola --> TurnoRepository
ConsultarEstadoCola --> EstrategiaOrden : la inyecta en Cola

%% FACADE
ServicioTurnos --> SolicitarTurno
ServicioTurnos --> LlamarSiguiente
ServicioTurnos --> AtenderTurno
ServicioTurnos --> CancelarTurno
ServicioTurnos --> ConsultarEstadoCola
ServicioTurnos --> ListarTiposDeTurno

%% PUERTOS Y ADAPTADORES
TurnoRepository <|.. SQLiteTurnoRepository
API_FastAPI --> ServicioTurnos : usa solo el Facade
API_FastAPI --> WebSocketNotificador : registra pantallas
main ..> API_FastAPI : arma
main ..> ServicioTurnos : arma
main ..> SQLiteTurnoRepository : arma
main ..> DifusorEventos : arma
main ..> WebSocketNotificador : arma
main ..> NotificadorConsola : arma
main ..> RegistroFabricas : arma

note for EstadoTurno "STATE: cada estado sobrescribe solo sus transiciones válidas. El resto lanza TransicionInvalida."
note for RegistroFabricas "FACTORY METHOD + registro: un tipo nuevo es otra subclase registrada en main.py (OCP)."
note for ServicioTurnos "FACADE: única puerta de entrada al núcleo para los adaptadores."
```

## Patrones en el diagrama

| Patrón | Abstracción | Concretos | Quién lo usa |
|---|---|---|---|
| State | `EstadoTurno` | `Esperando`, `Llamado`, `Atendido`, `Cancelado` | `Turno` (contexto) |
| Strategy | `EstrategiaOrden` | `PorLlegada`, `ConPrioridad` | `Cola` (la recibe inyectada) |
| Factory Method | `CreadorTurno.crear_turno` | `CreadorTurnoGeneral`, `CreadorTurnoPreferencial`, `CreadorTurnoCita` | `RegistroFabricas` y `SolicitarTurno` |
| Observer | `Notificador` (puerto) | `WebSocketNotificador`, `NotificadorConsola`, `DifusorEventos` | Los casos de uso (sujeto) |
| Facade | `ServicioTurnos` | — | `API_FastAPI` |
| Template Method (extra) | `TransicionDeTurno.ejecutar` | `AtenderTurno`, `CancelarTurno` | `ServicioTurnos` |
