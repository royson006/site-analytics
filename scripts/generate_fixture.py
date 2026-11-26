"""Genera eventos SINTÉTICOS con el mismo esquema que la tabla de D1.

Sirven para desarrollar y para el CI sin exponer datos reales: este repo es público
y los datos reales solo viven en D1 y en MotherDuck. Semilla fija → archivo reproducible.

    uv run python scripts/generate_fixture.py
"""

from __future__ import annotations

import json
import random
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

HOST = "rodrigolopez-dev.roy-006.workers.dev"
OUT = Path("fixtures/events_sample.jsonl")
START = datetime(2026, 10, 1, tzinfo=UTC)
DAYS = 45
SESSIONS = 900

LANDINGS = [
    ("/", 55),
    ("/servicios/", 10),
    ("/demos/", 5),
    ("/demos/menu/", 6),
    ("/demos/agenda/", 3),
    ("/ingeniero-de-datos/", 12),
    ("/en/data-engineer/", 9),
]
RECRUITER_PAGES = {"/ingeniero-de-datos/", "/en/data-engineer/"}
DEMOS = ["/demos/landing/", "/demos/menu/", "/demos/catalogo/", "/demos/agenda/"]
GIROS = ["restaurante", "tienda", "citas", "otro"]
PAQUETES = ["landing", "sitio", "micro-app"]
COUNTRIES = [("MX", 84), ("US", 7), ("CO", 3), ("ES", 2), ("AR", 2), ("CA", 2)]


def pick(rng: random.Random, weighted: list[tuple[str, int]]) -> str:
    values, weights = zip(*weighted, strict=True)
    return rng.choices(values, weights)[0]


def main() -> None:
    rng = random.Random(42)
    rows: list[dict] = []

    for _ in range(SESSIONS):
        # Más tráfico entre semana y en horario de día (hora de CDMX = UTC-6).
        day = START + timedelta(days=rng.randrange(DAYS))
        while day.weekday() >= 5 and rng.random() < 0.45:
            day = START + timedelta(days=rng.randrange(DAYS))
        t = day + timedelta(hours=rng.choice(range(14, 30)) % 24, minutes=rng.randrange(60))
        landing = pick(rng, LANDINGS)
        recruiter = landing in RECRUITER_PAGES
        referrer = pick(
            rng,
            [(None, 35), ("linkedin.com", 45), ("google.com", 20)]
            if recruiter
            else [
                (None, 40),
                ("google.com", 28),
                ("facebook.com", 14),
                ("instagram.com", 12),
                ("l.wl.co", 6),
            ],
        )
        utm = rng.random() < 0.12
        base = {
            "host": HOST,
            "session_id": str(uuid.UUID(int=rng.getrandbits(128))),
            "lang": "en" if landing.startswith("/en/") else "es",
            "device": pick(rng, [("mobile", 62), ("desktop", 33), ("tablet", 5)]),
            "browser": pick(
                rng, [("chrome", 58), ("safari", 30), ("edge", 6), ("firefox", 4), ("samsung", 2)]
            ),
            "country": pick(rng, COUNTRIES),
        }
        width = {"mobile": 390, "tablet": 820, "desktop": 1440}[base["device"]]

        # Los datos de la sesión se fijan como valores por defecto (se evalúan en esta vuelta).
        def emit(
            event: str,
            path: str,
            props: dict | None = None,
            first: bool = False,
            base: dict = base,
            referrer: str | None = referrer,
            utm: bool = utm,
            width: int = width,
        ) -> None:
            nonlocal t
            t += timedelta(seconds=rng.randint(4, 90))
            rows.append(
                {
                    **base,
                    "received_at": t.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                    "event": event,
                    "path": path,
                    "referrer_host": referrer if first else None,
                    "utm_source": ("facebook" if utm else None) if first else None,
                    "utm_medium": ("paid" if utm else None) if first else None,
                    "utm_campaign": ("lanzamiento" if utm else None) if first else None,
                    "viewport_w": width,
                    "props": json.dumps(props, separators=(",", ":")) if props else None,
                }
            )

        emit("page_view", landing, first=True)

        if recruiter:
            if rng.random() < 0.22:
                emit("cv_download", landing, {"lang": base["lang"], "source": "profile"})
            if rng.random() < 0.12:
                emit("linkedin_click", landing, {"source": "profile"})
            if rng.random() < 0.05:
                emit("email_click", landing, {"source": "profile"})
            continue

        demo = landing if landing in DEMOS else None
        if landing == "/" and rng.random() < 0.5:
            giro = rng.choice(GIROS)
            emit("giro_select", "/", {"giro": giro})
        if landing in {"/", "/servicios/"} and rng.random() < 0.28:
            emit("package_click", landing, {"paquete": rng.choice(PAQUETES)})
        if demo is None and rng.random() < 0.3:
            demo = rng.choice(DEMOS)
            emit("demo_open", landing, {"demo": demo, "source": "hero" if landing == "/" else "demos"})
            emit("page_view", demo)
        if demo and rng.random() < 0.55:
            emit("demo_preview", demo, {"demo": demo.strip("/").split("/")[-1]})
        if rng.random() < (0.16 if demo else 0.06):
            if demo:
                emit("whatsapp_click", demo, {"source": "demo-bar", "demo": demo})
            else:
                emit("whatsapp_click", landing, {"source": rng.choice(["hero", "float", "paquetes"])})

    rows.sort(key=lambda r: r["received_at"])
    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="\n") as fh:
        for i, row in enumerate(rows, start=1):
            fh.write(json.dumps({"id": i, **row}, ensure_ascii=False) + "\n")
    print(f"{len(rows)} eventos sintéticos → {OUT}")


if __name__ == "__main__":
    main()
