# site-analytics

Pipeline ELT de la analítica propia de mi sitio personal. Mide qué hacen los visitantes (sin cookies ni datos personales), lo carga a un data warehouse y lo modela con dbt para responder preguntas de negocio:

- ¿Qué canal trae visitas que terminan escribiéndome por WhatsApp?
- ¿Qué demo atrae más y cuál convierte más en contacto?
- ¿En qué etapa del embudo se pierde la gente?
- ¿Llegan reclutadores desde LinkedIn y descargan el CV?

> Este repo es público y **no contiene datos reales**. Para desarrollo y CI usa eventos sintéticos (`fixtures/`); los datos reales viven solo en Cloudflare D1 y MotherDuck.

## Arquitectura

```mermaid
flowchart LR
    A[Navegador<br/>track.ts · sendBeacon] -->|POST /api/e| B[Cloudflare Worker<br/>valida · filtra bots]
    B --> C[(Cloudflare D1<br/>events)]
    C -->|API REST · incremental| D[extract/d1_extract.py]
    D --> E[(MotherDuck<br/>raw.events)]
    E --> F[dbt<br/>staging → intermediate → marts]
    F --> G[(marts.*)]
    G --> H[Tablero público<br/>fase 3]
    I[GitHub Actions<br/>diario 06:00 CDMX] -.orquesta.-> D
    I -.-> F
```

| Capa | Herramienta | Por qué |
|---|---|---|
| Recolección | Cloudflare Worker + D1 | Mismo dominio que el sitio (sin bloqueadores de terceros), costo cero, SQLite en el edge. |
| Extracción | Python + `httpx` | Incremental por marca de agua (`id`), paginado e idempotente. |
| Warehouse | MotherDuck (DuckDB) | SQL analítico en la nube con plan gratuito; el mismo motor corre en local para desarrollo. |
| Transformación | dbt-duckdb | Modelos versionados, documentados y con tests de datos. |
| Orquestación | GitHub Actions | Un cron diario basta para el volumen; sin infraestructura que mantener. |

La recolección vive en el repo del sitio (`worker/index.ts`, `src/lib/track.ts`). Este repo empieza en D1.

## Modelos

```
raw.events                       ← tal cual desde D1
└─ staging.stg_events            tipado, hora CDMX, props JSON → columnas, sin hosts de prueba
   └─ intermediate.int_sessions  una fila por sesión: origen, audiencia, qué hizo
      ├─ marts.fct_sessions      hechos a nivel sesión
      ├─ marts.mart_daily        serie diaria con días vacíos en cero
      └─ marts.mart_funnel       visita → interactúa → ve demo → la prueba → escribe
   ├─ marts.mart_demos           sesiones, pruebas y contactos por demo
   └─ marts.mart_ctas            clics de contacto por ubicación del botón
```

**Calidad de datos** (`dbt build` falla si algo no cuadra):

- unicidad y no nulos en llaves; valores aceptados en eventos, dispositivos, canales y demos;
- reconciliación: la serie diaria suma exactamente las sesiones de `fct_sessions`;
- el embudo nunca crece de una etapa a la siguiente;
- ningún evento con fecha futura;
- frescura de la fuente: alerta si D1 lleva más de 36 h sin datos nuevos.

**Decisiones de modelado**

- *Sesión* = una pestaña (id aleatorio en `sessionStorage`). Sin cookies no hay "usuarios recurrentes", a propósito.
- *Audiencia* según la página de entrada: el perfil de Data Engineer = reclutador; el resto = negocio.
- *Conversión* = clic en WhatsApp o correo. Es intención de contacto, no un mensaje confirmado.
- *Hora local* fija UTC−6: México no tiene horario de verano desde 2022.
- Las sesiones de prueba se excluyen con un seed (`dbt/seeds/excluded_sessions.csv`) en lugar de borrarlas de la fuente.

## Correr en local

Requisitos: [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest                                                                       # tests del extractor
uv run python -m extract.d1_extract --target dev --from-file fixtures/events_sample.jsonl
uv run dbt build --project-dir dbt --profiles-dir dbt --target dev                  # modelos + tests
```

El warehouse local queda en `warehouse/dev.duckdb` (ignorado por git). Para explorar:

```bash
uv run python -c "import duckdb; print(duckdb.sql(\"select * from 'warehouse/dev.duckdb'.marts.mart_funnel\"))"
```

`scripts/generate_fixture.py` regenera los datos sintéticos (semilla fija, mismo resultado siempre).

## Producción

El workflow `pipeline` corre diario y bajo demanda. Necesita estos secretos del repositorio:

| Secreto | Qué es |
|---|---|
| `CLOUDFLARE_ACCOUNT_ID` | ID de la cuenta de Cloudflare |
| `D1_DATABASE_ID` | ID de la base D1 `rodrigolopez-analytics` |
| `CLOUDFLARE_API_TOKEN` | Token con permiso **solo de lectura** sobre D1 |
| `MOTHERDUCK_TOKEN` | Token de acceso de MotherDuck |

## Privacidad

No se guarda IP, user agent completo, nombre, teléfono ni correo. Se respeta Do Not Track y GPC. Aviso completo en el [aviso de privacidad del sitio](https://rodrigolopez-dev.roy-006.workers.dev/privacidad/).
