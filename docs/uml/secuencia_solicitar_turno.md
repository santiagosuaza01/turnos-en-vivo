# Diagrama de secuencia — "solicitar turno → notificación a la pantalla"

Escenario: un cliente toca **General** en el kiosko. Ya hay 3 personas esperando y la pantalla pública está conectada por WebSocket.

```mermaid
sequenceDiagram
    autonumber
    box rgb(236,242,255) Navegadores
        actor K as Kiosko
        participant P as Pantalla
    end
    box rgb(255,244,230) Infraestructura
        participant API as API FastAPI
        participant WSN as WebSocketNotificador
        participant LOG as NotificadorConsola
        participant DB as SQLiteTurnoRepository
    end
    box rgb(232,247,240) Aplicacion
        participant S as ServicioTurnos (Facade)
        participant UC as SolicitarTurno
        participant Q as ConsultarEstadoCola
        participant D as DifusorEventos
    end
    box rgb(243,238,255) Dominio
        participant R as RegistroFabricas
        participant F as CreadorTurnoGeneral
        participant C as Cola + EstrategiaOrden
    end

    Note over P,WSN: Antes, la pantalla abrió WS /ws y recibió estado_inicial

    K->>API: POST /api/turnos con tipo GENERAL
    API->>S: solicitar_turno("GENERAL")
    activate S
    Note right of S: toma el candado (un número por persona)
    S->>UC: ejecutar("GENERAL")
    activate UC
    UC->>R: obtener("GENERAL")
    R-->>UC: CreadorTurnoGeneral
    UC->>DB: siguiente_secuencia("GENERAL", hoy)
    DB-->>UC: 4
    UC->>F: emitir(4, ahora)
    F->>F: crear_turno("G-004") (factory method)
    F-->>UC: Turno G-004 en estado Esperando
    UC->>DB: guardar(turno)
    DB-->>UC: turno con id asignado
    UC->>Q: ejecutar()
    Q->>DB: listar_activos()
    DB-->>Q: turnos activos
    Q->>C: instantanea() ordenada por la estrategia
    C-->>Q: EstadoCola
    Q-->>UC: EstadoCola
    UC->>D: notificar(EventoTurno TURNO_SOLICITADO)
    Note over D: recorre sus observadores uno tras otro (no en paralelo)
    D->>WSN: notificar(evento)
    WSN->>WSN: serializa a JSON y encola con call_soon_threadsafe
    D->>LOG: notificar(evento)
    LOG->>LOG: escribe el evento en el log del servidor
    UC->>UC: turnos_antes = posicion_de(G-004) en esa misma EstadoCola = 3
    UC-->>S: TicketEmitido G-004 con turnos_antes 3
    deactivate UC
    S-->>API: TicketEmitido
    deactivate S
    API-->>K: 201 Created con codigo G-004 y turnos_antes 3
    K->>K: muestra el ticket G-004

    Note over WSN: El despachador del event loop envía en orden
    WSN-)P: send_json con evento turno_solicitado y la cola completa
    P->>P: pintar(cola) y actualizar Próximos
```

## Lectura del diagrama

1. **Kiosko → API (pasos 1–2).** El adaptador de entrada traduce HTTP a **una sola** llamada al Facade. No contiene lógica de negocio.
2. **Facade (pasos 2–3).** `ServicioTurnos` serializa la operación con un candado y delega en el caso de uso.
3. **Factory Method (pasos 4–10).** El registro entrega la fábrica del tipo pedido, sin `if/elif`. La fábrica arma el código `G-004` con el consecutivo del día que le da el repositorio.
4. **Persistencia (pasos 11–12).** El caso de uso guarda el turno a través del puerto `TurnoRepository`. No sabe que detrás está SQLite.
5. **Strategy (pasos 13–18).** Se arma la `Cola` con la estrategia inyectada para obtener la foto de la cola ya ordenada.
6. **Observer (pasos 19–23).** El caso de uso notifica al puerto `Notificador`. El `DifusorEventos` reparte el evento a sus dos observadores, uno tras otro. El `WebSocketNotificador` no envía en ese momento: encola el mensaje para que el event loop lo mande, así el hilo de la petición no se bloquea.
7. **Posición del ticket (paso 24).** El caso de uso calcula `turnos_antes` con la misma `EstadoCola` que acaba de enviar a las pantallas, todavía dentro del candado del Facade. Así el ticket y la pantalla siempre coinciden.
8. **Respuesta (pasos 25–28).** El kiosko recibe su ticket (`TicketEmitido` serializado a JSON).
9. **Tiempo real (pasos 29–30).** El despachador envía el evento a **todas** las pantallas conectadas, en orden. La pantalla se redibuja con la cola que viene en el mensaje, sin volver a consultar al servidor.
