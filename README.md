# Turnos en vivo

Sistema de turnos para un negocio (barbería, consultorio) con tres pantallas web que se actualizan **en tiempo real**:

- **Kiosko:** el cliente pide su turno (`G-001`, `P-001`, `C-001`).
- **Panel de operador:** llama al siguiente, marca atendido o cancela.
- **Pantalla pública:** muestra el turno llamado y la cola.

Proyecto final de **Arquitectura Cliente-Servidor**. Servidor **FastAPI** con **WebSocket** y **SQLite**, organizado con **arquitectura hexagonal** (puertos y adaptadores) y los patrones GoF State, Strategy, Factory Method, Observer y Facade.

---

## Requisitos

- **Python 3.12** o superior.
- Un navegador moderno (Chrome, Edge, Firefox, Safari).

> ¿No tienes Python 3.12? Con [uv](https://docs.astral.sh/uv/) puedes instalarlo sin tocar el Python del sistema: `uv python install 3.12`.

## Instalación

```bash
cd turnos-en-vivo

# 1. Crear y activar el entorno virtual
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 2. Instalar dependencias
pip install -r requirements.txt
```

`requirements.txt` instala FastAPI, uvicorn (servidor ASGI con soporte WebSocket), httpx (para el cliente de pruebas) y pytest.

## Cómo correr

```bash
uvicorn turnos.main:app --reload
```

El servidor queda en `http://localhost:8000` y crea el archivo `turnos.db` (SQLite) en la carpeta actual.

### URLs de las pantallas

| Pantalla | URL |
|---|---|
| Kiosko (pedir turno) | <http://localhost:8000/kiosko> |
| Panel de operador | <http://localhost:8000/operador> |
| Pantalla pública | <http://localhost:8000/pantalla> |
| Índice con enlaces | <http://localhost:8000/> |
| API interactiva (Swagger) | <http://localhost:8000/docs> |

Para ver el tiempo real, abre las tres en pestañas o ventanas distintas. Pide un turno en el kiosko y llámalo desde el operador: la pantalla cambia al instante.

En la pantalla pública, pulsa **"Activar sonido"** una vez para oír la campanita en cada llamado (los navegadores no permiten reproducir sonido sin un clic previo).

### Usarlo desde otros dispositivos (celular, TV, otra computadora)

```bash
uvicorn turnos.main:app --host 0.0.0.0 --port 8000
```

Luego, desde cualquier dispositivo de la **misma red Wi-Fi**, abre `http://<IP-de-tu-computador>:8000/pantalla`.

Para averiguar la IP: en macOS `ipconfig getifaddr en0`, en Windows `ipconfig` (dirección IPv4) y en Linux `hostname -I`. Si no carga, revisa que el firewall permita conexiones al puerto 8000.

### Configuración opcional

| Variable de entorno | Valores | Por defecto |
|---|---|---|
| `TURNOS_DB` | ruta del archivo SQLite | `turnos.db` |
| `TURNOS_ESTRATEGIA` | `prioridad` (preferenciales primero) o `llegada` (orden estricto) | `prioridad` |

```bash
TURNOS_ESTRATEGIA=llegada uvicorn turnos.main:app --reload
```

Para empezar desde cero, detén el servidor y borra `turnos.db`.

## Pruebas

```bash
pytest
```

Hay 131 pruebas que cubren:

- Dominio: estados, fábricas, estrategias y cola.
- Casos de uso a través del Facade.
- Repositorio SQLite (con pruebas de contrato compartidas con un repositorio en memoria).
- API REST y WebSocket de punta a punta.
- Reglas de arquitectura: que `domain/` y `application/` no importen lo que no deben y que no haya `if/elif` sobre tipo o estado.

## Estructura

```
turnos-en-vivo/
├── turnos/
│   ├── domain/            # Entidades, patrones y PUERTOS. Solo librería estándar.
│   │   ├── turno.py           Turno (contexto del State) y Prioridad
│   │   ├── estados.py         State: EstadoTurno, Esperando, Llamado, Atendido, Cancelado
│   │   ├── estrategias.py     Strategy: EstrategiaOrden, PorLlegada, ConPrioridad
│   │   ├── cola.py            Cola (recibe la estrategia) y EstadoCola
│   │   ├── fabricas.py        Factory Method: CreadorTurno, General, Preferencial, Cita, RegistroFabricas
│   │   ├── eventos.py         EventoTurno y TipoEvento
│   │   ├── puertos.py         Puertos: TurnoRepository, Notificador (Observer)
│   │   └── excepciones.py     Errores de dominio
│   ├── application/       # Casos de uso + Facade. Solo depende de domain/.
│   │   ├── casos_uso.py       SolicitarTurno, LlamarSiguiente, AtenderTurno, CancelarTurno, ...
│   │   ├── difusor.py         DifusorEventos (varios observadores)
│   │   └── servicio.py        Facade ServicioTurnos
│   ├── infrastructure/    # Adaptadores
│   │   ├── sqlite_repositorio.py     SQLiteTurnoRepository
│   │   ├── websocket_notificador.py  WebSocketNotificador
│   │   ├── notificador_consola.py    NotificadorConsola
│   │   ├── serializadores.py         Dominio → JSON
│   │   └── api.py                    API FastAPI (REST + /ws + páginas)
│   └── main.py            # Composition root: aquí y solo aquí se conectan las dependencias
├── static/                # kiosko.html, operador.html, pantalla.html (+ index, comun.js, estilos.css)
├── tests/                 # pytest
├── docs/
│   ├── arquitectura.md        Arquitectura, patrones y decisiones
│   ├── bitacora_ia.md         Bitácora de uso de IA por etapa
│   └── uml/                   Diagrama de clases y de secuencia (Mermaid)
├── requirements.txt
└── pyproject.toml         # Configuración de pytest
```

## Documentación

- [docs/arquitectura.md](docs/arquitectura.md): arquitectura hexagonal, qué problema resuelve cada patrón, tiempo real, concurrencia, decisiones y limitaciones.
- [docs/uml/diagrama_clases.md](docs/uml/diagrama_clases.md): diagrama de clases por capas y patrones.
- [docs/uml/secuencia_solicitar_turno.md](docs/uml/secuencia_solicitar_turno.md): secuencia "solicitar turno → notificación a la pantalla".
- [docs/bitacora_ia.md](docs/bitacora_ia.md): bitácora del uso de IA en cada etapa.

Los diagramas están en Mermaid; GitHub y la extensión de Markdown de VS Code los muestran dibujados.
