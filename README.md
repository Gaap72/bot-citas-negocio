# Bot de Citas para Negocio Local (`bot-citas-negocio`)

[![Demo del bot de citas: chat simulado y vista del dueño](docs/captura.png)](https://gaap72.github.io/bot-citas-negocio/)

[![CI](https://github.com/Gaap72/bot-citas-negocio/actions/workflows/ci.yml/badge.svg)](https://github.com/Gaap72/bot-citas-negocio/actions/workflows/ci.yml)
[![Licencia: MIT](https://img.shields.io/badge/Licencia-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)
![Sin dependencias externas](https://img.shields.io/badge/Dependencias-Solo%20stdlib-2e7d32.svg)

Bot de Telegram escrito en **Python 3.11+** usando **únicamente la biblioteca estándar** (`urllib`, `sqlite3`, `json`, `threading`, `logging`) para que los clientes de un negocio local (barbería, consultorio, estética, estudio) puedan agendar, consultar y cancelar citas por su cuenta, con recordatorios automáticos y control directo para el dueño.

- **Demo interactiva en el navegador (simulación sin registro):** [https://gaap72.github.io/bot-citas-negocio/](https://gaap72.github.io/bot-citas-negocio/)

---

## ¿Qué problema resuelve?

En muchos negocios locales las citas se coordinan manualmente por mensajes sueltos: se pierden horarios, hay dobles reservas cuando dos personas piden la misma hora, se olvidan recordatorios y el dueño tiene que contestar lo mismo mientras atiende.

Este bot automatiza ese flujo de forma ligera y fácil de mantener:

- El cliente agenda en pocos toques usando botones en Telegram (sin formularios complicados).
- Solo se muestran días y horarios realmente disponibles según horario semanal, descanso, festivos, bloqueos y duración del servicio.
- Las citas se guardan en **SQLite** con protección contra dobles reservas concurrentes.
- El sistema envía **recordatorios automáticos 24 h y 2 h antes** (marcados en la base de datos).
- El dueño recibe avisos instantáneos en su chat y gestiona su día con comandos simples.

---

## Flujo de uso

```text
Cliente en Telegram
  │
  ├─ /start ──► [ Agendar cita ] [ Mis citas ] [ Ubicación y horario ]
  │                    │               │
  │                    ▼               └─► Lista citas futuras ──► [ Cancelar ] (si cumple plazo)
  │              1. Elegir servicio                                       │
  │                    │                                                  ▼
  │                    ▼                                        Actualiza SQLite + aviso al dueño
  │              2. Elegir día (solo días con huecos)
  │                    │
  │                    ▼
  │              3. Elegir hora (cabe antes del descanso/cierre)
  │                    │
  │                    ▼
  │              4. Resumen (servicio, día, hora, precio) ──► [ Confirmar cita ]
  │                                                                 │
  │                                                                 ▼
  │                                                    Transacción BEGIN IMMEDIATE
  │                                                    en SQLite (sin solapamientos)
  │                                                                 │
  │                                        ┌────────────────────────┴──────────────────────┐
  │                                        ▼                                               ▼
  │                              Confirmación al cliente                        Aviso inmediato al dueño
  │                                        │                                         (ADMIN_CHAT_ID)
  │                                        ▼
  │                        Hilo de recordatorios (cada 60 s)
  │                        └─► Aviso 24 h y 2 h antes (si se reservó con esa antelación)
```

---

## Cómo crear el bot con BotFather y ponerlo en marcha (paso a paso)

No necesitas conocimientos avanzados ni instalar librerías externas para arrancar el bot:

### 1. Instalar Python 3.11 o superior
Descarga Python 3.11+ desde [python.org/downloads](https://www.python.org/downloads/).
- En **Windows**, marca la casilla **"Add python.exe to PATH"** antes de pulsar *Install*.
- Comprueba que quedó listo abriendo una terminal y ejecutando:

```bash
python --version
```

### 2. Crear tu bot en Telegram
1. Abre Telegram y busca a **@BotFather** (cuenta oficial verificada).
2. Envía el comando `/newbot`.
3. Escribe el nombre visible del bot (por ejemplo, `Barbería Ejemplo Citas`).
4. Escribe un nombre de usuario que termine en `bot` (por ejemplo, `barberia_ejemplo_citas_bot`).
5. BotFather te entregará un **token** parecido a `123456789:AAH...`. Guárdalo en privado y no lo compartas.

### 3. Obtener tu ID de chat de dueño y activar los avisos (opcional, recomendado)
1. Para usar `/hoy`, `/manana`, `/bloquear`, `/desbloquear` y `/cancelar`, necesitas tu `ADMIN_CHAT_ID` numérico. Puedes obtenerlo enviando un mensaje a un bot utilitario como `@userinfobot` o revisando una actualización de tu propio bot.
2. **Importante:** abre el chat de tu nuevo bot desde la cuenta del dueño y envíale `/start` al menos una vez. Por seguridad de Telegram, ningún bot puede escribirte avisos si tú no iniciaste la conversación primero.

### 4. Configurar el entorno
Copia el archivo de ejemplo y coloca tus valores:

- En **Linux / macOS**:
  ```bash
  cp .env.example .env
  ```
- En **Windows** (PowerShell o Símbolo del sistema):
  ```powershell
  copy .env.example .env
  ```

Edita `.env`:

```env
TELEGRAM_BOT_TOKEN=tu_token_de_botfather
ADMIN_CHAT_ID=123456789
CITAS_CONFIG=negocio.ejemplo.json
# CITAS_DB=citas.db
```

*(Deja `CITAS_DB` comentada si vas a usar Docker para no sobrescribir `/data/citas.db`; en ejecución local usará `citas.db` automáticamente.)*

### 5. Comprobar la configuración sin conectarse a Telegram
Antes de arrancar el bot, valida tu JSON y revisa qué huecos genera para hoy y mañana:

```bash
python -m citas --comprobar
```

### 6. Iniciar el bot
```bash
python -m citas
```

Si instalaste el paquete (`pip install -e .`), también puedes arrancarlo con:

```bash
bot-citas
```

Para detenerlo limpiamente presiona `Ctrl+C`.

### Con Docker
Crea primero la carpeta local donde vivirá la base de datos SQLite y pásale el volumen `/data`. En Linux, el contenedor corre con el usuario `botuser` (**UID 1000**), así que esa carpeta debe tener permiso de escritura para ese UID:

```bash
mkdir -p datos
# En Linux, si tu usuario no es UID 1000, ajusta el propietario:
sudo chown -R 1000:1000 datos

docker build -t bot-citas-negocio .
docker run --rm --env-file .env -e CITAS_DB=/data/citas.db -v "$(pwd)/datos:/data" bot-citas-negocio
```

---

## Comandos disponibles

### Cliente
- `/start`: abre el menú principal con botones (**Agendar cita**, **Mis citas**, **Ubicación y horario**).
- Toda la reserva y cancelación funciona con teclados en línea (botones).

### Dueño (solo permitidos desde `ADMIN_CHAT_ID`)
Cualquier otro chat que intente usar estos comandos recibe `Comando no disponible.`

| Comando | Descripción |
| --- | --- |
| `/hoy` | Muestra las citas confirmadas y bloqueos de hoy. |
| `/manana` | Muestra las citas confirmadas y bloqueos de mañana. |
| `/bloquear AAAA-MM-DD HH:MM HH:MM [motivo]` | Bloquea un intervalo futuro para impedir nuevas citas (rechaza horarios pasados y avisa si coincide con citas ya confirmadas). |
| `/desbloquear` o `/desbloquear ID` | Lista los bloqueos activos (con botones) o elimina uno por su ID. |
| `/cancelar ID motivo` | Cancela una cita confirmada y avisa automáticamente al cliente con el motivo. |

---

## Cómo adaptarlo a otro negocio

Toda la lógica del negocio vive en un archivo JSON como [`negocio.ejemplo.json`](negocio.ejemplo.json). Para adaptarlo a un consultorio dental, salón de uñas o estudio fotográfico solo crea una copia (por ejemplo `mi-negocio.json`) y ajusta:

- `nombre` y `direccion`: datos visibles para el cliente.
- `desfase_utc`: desfase fijo respecto a UTC (por ejemplo `"-06:00"` para Yucatán y centro de México, sin horario de verano).
- `horario`: bloques por día (`lunes` a `domingo`). Puedes definir descansos poniendo dos tramos (ej. `10:00–14:00` y `16:00–20:00`) o cerrar un día dejándolo en `[]`.
- `festivos`: lista de fechas `AAAA-MM-DD` cerradas.
- `servicios`: lista con `id` corto (hasta 16 caracteres alfanuméricos/`_`/`-`), `nombre`, `duracion_min` y `precio_mxn`.
- `intervalo_huecos_min`, `antelacion_minima_min`, `dias_maximos_adelante` y `horas_minimas_cancelacion`.

Al iniciar, `citas/config.py` valida el archivo completo y detiene el arranque con un mensaje claro si falta algún campo o hay horarios solapados.

---

## Seguridad y fiabilidad

- **Token protegido:** `TELEGRAM_BOT_TOKEN` se lee desde variables de entorno y pasa por `enmascarar_token` y `FiltroEnmascararToken`, enmascarando el token en mensajes de error, registros de `logging` y excepciones registradas, aunque `urllib` incluya la URL completa.
- **Validación en servidor de `callback_data`:** todos los `callback_data` respetan el límite de 64 bytes de Telegram y se revalidan en cada clic (existencia del servicio, validez de fecha/hora, dígitos ASCII, propiedad de la cita por `chat_id`, plazo mínimo de cancelación y disponibilidad actual del hueco). Datos manipulados o caducados responden con un mensaje amable.
- **Sin dobles reservas:** las altas se ejecutan dentro de una transacción `BEGIN IMMEDIATE` en SQLite comprobando citas activas y bloqueos, respaldada además por triggers SQL (`BEFORE INSERT` y `BEFORE UPDATE`) que impiden solapamientos incluso bajo concurrencia.
- **Escapado HTML:** nombres de clientes, motivos de cancelación y textos dinámicos se escapan con `html.escape` antes de enviarse con `parse_mode="HTML"`.
- **Resiliencia con Telegram:** reintentos con espera exponencial ante fallos de red o HTTP 5xx, respeto automático de `retry_after` en respuestas HTTP 429, salida inmediata con mensaje claro ante errores 401/404 de token inválido y confirmación del último `offset` al cerrar (`getUpdates` con `timeout=0`) para no reprocesar el último lote al reiniciar.
- **Recordatorios persistidos:** los avisos de 24 h y 2 h se marcan en SQLite justo después de enviarse para que un reinicio normal no los repita (solo una caída abrupta exactamente entre el envío a Telegram y el guardado en SQLite podría repetir un aviso). Se omiten citas canceladas o pasadas, no se envía un aviso a citas reservadas con menos antelación que ese aviso (24 h o 2 h), y cada recordatorio indica fecha y hora explícitas además de "hoy" o "mañana".

---

## Pruebas y verificación

Las pruebas no requieren internet (usan un cliente de Telegram simulado y un reloj inyectable):

```bash
python -B -m pytest -q -p no:cacheprovider
python -m ruff check .
python -m citas --comprobar
```

Cobertura incluida en `tests/`:
- Validación de configuración (`tests/test_config.py`).
- Cálculo de huecos con descansos, festivos (2026 y 2027), domingos, antelación mínima, servicios que no caben antes del descanso/cierre, citas existentes y bloqueos (`tests/test_agenda.py`).
- Doble reserva concurrente con múltiples hilos bloqueada por `BEGIN IMMEDIATE` y triggers SQLite (`tests/test_almacen.py`).
- Flujo completo de reserva, hueco ocupado entre elegir y confirmar, cancelación dentro/fuera de plazo, intento de cancelar cita ajena, callbacks manipulados o >64 bytes, dígitos Unicode no ASCII, avisos de `/bloquear` sobre fechas pasadas o citas confirmadas, escapado HTML y permisos del dueño (`tests/test_bot.py`).
- Recordatorios de 24 h y 2 h enviados una sola vez tras reiniciar la BD, omisión en canceladas/pasadas y en citas reservadas con menos antelación que el aviso, y cálculo correcto de "hoy"/"mañana" (`tests/test_recordatorios.py`).
- Avance de `offset` en `getUpdates`, respeto de HTTP 429 `retry_after`, reintentos y ausencia del token en logs, errores y tracebacks registrados (`tests/test_telegram.py`).
- Modo `--comprobar`, salida clara ante HTTP 401/404 y confirmación del último `offset` al cerrar con `Ctrl+C` (`tests/test_cli.py`).

---

## Limitaciones honestas

- **Una sola agenda / un solo recurso:** pensado para un profesional independiente o un negocio con una sola silla/consultorio. No gestiona múltiples barberos o salas en paralelo.
- **Sin pagos en línea:** el bot muestra precios en MXN y confirma la cita, pero el cobro se realiza en el local.
- **Desfase UTC fijo:** usa `datetime.timezone` con un desfase fijo (ideal para regiones sin horario de verano como Yucatán y el centro de México). En zonas con cambio de horario estacional habría que actualizar el desfase manualmente o adaptar la configuración.
- **Long polling en un solo proceso:** adecuado para el volumen habitual de un negocio local; no está pensado para despliegue horizontal en múltiples réplicas simultáneas.

## Uso y atribución

Puedes usar este código bajo la licencia MIT, también en proyectos comerciales. La condición es conservar el aviso de copyright y el texto de la licencia. Si te sirve, se agradece una mención con enlace a [este repositorio](https://github.com/Gaap72/bot-citas-negocio).

Los archivos llevan un encabezado de autoría y un identificador de origen (`gaap72-fp-90fb175938`) que solo sirve para reconocer copias: es texto fijo y no recopila ni envía datos. Más en [NOTICE](NOTICE) y [CITATION.cff](CITATION.cff).

---

## English

### Overview

`bot-citas-negocio` is a **Python 3.11+** Telegram appointment bot built with the **standard library only** (`urllib`, `sqlite3`, `json`, `threading`, `logging` — zero third-party runtime dependencies). It is designed for local businesses (barbershops, clinics, salons, studios) that want clients to book, review, and cancel appointments directly in Telegram while the owner gets instant alerts and simple daily management commands.

- **Interactive browser simulation (no Telegram account needed):** [https://gaap72.github.io/bot-citas-negocio/](https://gaap72.github.io/bot-citas-negocio/)

### What Problem Does It Solve?

Many local businesses still schedule appointments through ad-hoc chat messages, leading to missed bookings, double-booked slots, forgotten reminders, and constant interruptions while serving clients. This bot automates the entire flow with zero external runtime dependencies:

- Clients book in a few taps using Telegram inline keyboards.
- Only genuinely available days and times are shown (respecting weekly hours, midday breaks, holidays, owner blocks, lead time, and service duration).
- Bookings are stored in **SQLite** with concurrency-safe double-booking protection.
- An in-process background worker sends **24-hour and 2-hour reminders**.
- The owner receives instant notifications and controls the schedule with lightweight Telegram commands.

### Booking Flow

```text
Client in Telegram
  │
  ├─ /start ──► [ Book appointment ] [ My appointments ] [ Location & hours ]
  │                    │                      │
  │                    ▼                      └─► Lists upcoming bookings ──► [ Cancel ] (within policy)
  │              1. Choose service                                                │
  │                    │                                                          ▼
  │                    ▼                                               Updates SQLite + alerts owner
  │              2. Choose day (only open days with free slots)
  │                    │
  │                    ▼
  │              3. Choose time (full service fits before break/closing)
  │                    │
  │                    ▼
  │              4. Review summary (service, day, time, price) ──► [ Confirm booking ]
  │                                                                      │
  │                                                                      ▼
  │                                                         SQLite BEGIN IMMEDIATE
  │                                                         transaction (no overlaps)
  │                                                                      │
  │                                           ┌──────────────────────────┴───────────────────────┐
  │                                           ▼                                                  ▼
  │                                Confirmation to client                              Instant alert to owner
  │                                           │                                           (ADMIN_CHAT_ID)
  │                                           ▼
  │                           Reminder worker (runs every 60 s)
  │                           └─► 24 h & 2 h reminders (if booked that far ahead)
```

### Step-by-Step Setup with BotFather

1. **Install Python 3.11 or newer**
   Download Python from [python.org/downloads](https://www.python.org/downloads/). On **Windows**, check **"Add python.exe to PATH"** during installation, then verify with `python --version`.

2. **Create your bot in Telegram**
   - Open Telegram and message **@BotFather**.
   - Send `/newbot`, choose a display name (e.g., `Barbería Ejemplo Citas`), and pick a username ending in `bot`.
   - Save the **bot token** privately.

3. **Get your owner chat ID and activate alerts (optional, recommended)**
   - Retrieve your numeric `ADMIN_CHAT_ID` (for example via `@userinfobot` or a test update to your bot).
   - **Important:** open a chat with your new bot from the owner's Telegram account and send `/start` at least once. Telegram does not allow a bot to initiate conversations with users who have not messaged it first.

4. **Configure environment variables**
   - On **Linux / macOS**: `cp .env.example .env`
   - On **Windows** (PowerShell / CMD): `copy .env.example .env`
   - Edit `.env` and set `TELEGRAM_BOT_TOKEN` (and `ADMIN_CHAT_ID` if you want owner commands/alerts). Keep `CITAS_DB` commented out if you plan to run with Docker so `/data/citas.db` is preserved.

5. **Validate configuration without contacting Telegram**
   ```bash
   python -m citas --comprobar
   ```

6. **Run the bot**
   ```bash
   python -m citas
   ```
   (Or `bot-citas` if installed via `pip install -e .`.) Press `Ctrl+C` for a clean, immediate shutdown.

7. **Running with Docker**
   Create the host data directory first so SQLite persists across container runs. On Linux, the container runs as `botuser` (**UID 1000**), so ensure `./datos` is writable by UID 1000:
   ```bash
   mkdir -p datos
   # On Linux, if your host user is not UID 1000:
   sudo chown -R 1000:1000 datos

   docker build -t bot-citas-negocio .
   docker run --rm --env-file .env -e CITAS_DB=/data/citas.db -v "$(pwd)/datos:/data" bot-citas-negocio
   ```

### Commands

#### Client
- `/start`: opens the inline menu (**Agendar cita**, **Mis citas**, **Ubicación y horario**). All booking and cancellation actions use inline buttons.

#### Owner (`ADMIN_CHAT_ID` only)
Any other chat receives `Comando no disponible.`

| Command | Description |
| --- | --- |
| `/hoy` | Lists today's confirmed appointments and active blocks. |
| `/manana` | Lists tomorrow's confirmed appointments and active blocks. |
| `/bloquear YYYY-MM-DD HH:MM HH:MM [reason]` | Blocks a future time range (rejects past slots and warns if it overlaps existing confirmed bookings). |
| `/desbloquear` or `/desbloquear ID` | Lists active blocks with inline removal buttons, or removes one by ID. |
| `/cancelar ID reason` | Cancels a confirmed appointment and notifies the client with the given reason. |

### Adapting to Another Business

Copy `negocio.ejemplo.json` and customize the business name, address, fixed UTC offset (e.g., `"-06:00"`), weekly schedule blocks (with optional midday breaks or empty `[]` for closed days), holidays, services (ID, name, duration, MXN price), slot interval, minimum lead time, max days ahead, and minimum cancellation notice. Startup validation catches malformed or overlapping schedules immediately.

### Security & Reliability

- **Token masking:** `TELEGRAM_BOT_TOKEN` is loaded from environment variables and redacted by `enmascarar_token` and `FiltroEnmascararToken` across error messages, log records, and logged tracebacks.
- **Server-side callback validation:** all `callback_data` payloads respect Telegram's 64-byte limit and are revalidated on every tap (valid service/date/time, ASCII digits, appointment ownership by `chat_id`, cancellation window, and live slot availability).
- **Concurrency-safe bookings:** insertions run inside SQLite `BEGIN IMMEDIATE` transactions checking active appointments and blocks, backed by `BEFORE INSERT` / `BEFORE UPDATE` triggers to block concurrent double bookings.
- **HTML escaping:** all user-provided strings (client names, cancellation reasons) are escaped via `html.escape` before sending HTML messages.
- **Telegram resilience & clean shutdown:** exponential backoff on network/5xx errors, HTTP 429 `retry_after` compliance, immediate exit with a clear error on invalid token (HTTP 401/404), and final `offset` acknowledgement (`getUpdates` with `timeout=0`) on shutdown to avoid replaying the last batch after a restart.
- **Persisted reminders:** 24 h and 2 h reminders are flagged in SQLite right after delivery so normal restarts do not repeat them (only an abrupt crash strictly between Telegram delivery and the SQLite update could duplicate one). Cancelled/past bookings are skipped, bookings made with less notice than a reminder (24 h or 2 h) skip that reminder, and every reminder displays explicit date/time alongside the accurately computed "today"/"tomorrow" label.

### Running Tests & Lint

All tests run offline using an injectable clock and simulated Telegram client:

```bash
python -B -m pytest -q -p no:cacheprovider
python -m ruff check .
python -m citas --comprobar
```

### Honest Limitations

- **Single calendar / single resource:** built for one practitioner or single-chair business rather than multi-staff scheduling.
- **No online payments:** displays prices in MXN and confirms slots; payment is handled in person.
- **Fixed UTC offset:** intentionally uses `datetime.timezone` without `zoneinfo` (ideal for regions without DST such as Yucatán and central Mexico).
- **Single-process long polling:** well-suited for local business traffic, not multi-instance horizontal scaling.

### License

MIT License — see [`LICENSE`](LICENSE).

### Use and attribution

You may use this code under the MIT License, including in commercial projects, as long as you keep the copyright notice and the license text. If you find it useful, a mention linking to [this repository](https://github.com/Gaap72/bot-citas-negocio) is appreciated.

Files carry an authorship header and an origin identifier (`gaap72-fp-90fb175938`) whose only purpose is to recognize copies: it is fixed text and neither collects nor sends data. See [NOTICE](NOTICE) and [CITATION.cff](CITATION.cff).
