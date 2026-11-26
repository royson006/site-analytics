"""Extracción incremental: Cloudflare D1 → capa raw del warehouse.

- Incremental por marca de agua: solo pide filas con ``id`` mayor al máximo ya cargado.
- Idempotente: si se corre dos veces, el anti-join evita duplicados.
- Paginado: pide bloques de ``PAGE_SIZE`` filas para no exceder límites de la API.
- ``--from-file`` carga un JSONL (datos sintéticos) para desarrollo y CI sin tocar D1.

Uso:
    uv run python -m extract.d1_extract --target dev --from-file fixtures/events_sample.jsonl
    uv run python -m extract.d1_extract --target prod      # requiere variables de entorno
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

import duckdb
import httpx

log = logging.getLogger("extract")

COLUMNS: tuple[str, ...] = (
    "id",
    "received_at",
    "event",
    "host",
    "path",
    "referrer_host",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "session_id",
    "lang",
    "device",
    "browser",
    "country",
    "viewport_w",
    "props",
)
PAGE_SIZE = 1000
DEV_PATH = Path("warehouse/dev.duckdb")
PROD_DATABASE = "site_analytics"

RAW_DDL = """
create schema if not exists raw;
create table if not exists raw.events (
    id            bigint    not null,
    received_at   varchar   not null,
    event         varchar   not null,
    host          varchar   not null,
    path          varchar   not null,
    referrer_host varchar,
    utm_source    varchar,
    utm_medium    varchar,
    utm_campaign  varchar,
    session_id    varchar   not null,
    lang          varchar,
    device        varchar,
    browser       varchar,
    country       varchar,
    viewport_w    integer,
    props         varchar,
    _loaded_at    timestamp not null
);
"""


class D1Client:
    """Cliente mínimo de la API REST de D1 (solo lectura)."""

    def __init__(self, account_id: str, database_id: str, token: str, http: httpx.Client | None = None):
        self.url = (
            f"https://api.cloudflare.com/client/v4/accounts/{account_id}/d1/database/{database_id}/query"
        )
        self.http = http or httpx.Client(timeout=30)
        self.headers = {"Authorization": f"Bearer {token}"}

    def query(self, sql: str, params: list | None = None) -> list[dict]:
        resp = self.http.post(self.url, headers=self.headers, json={"sql": sql, "params": params or []})
        resp.raise_for_status()
        body = resp.json()
        if not body.get("success"):
            raise RuntimeError(f"D1 respondió con error: {body.get('errors')}")
        return body["result"][0]["results"]

    def events_after(self, last_id: int, page_size: int = PAGE_SIZE) -> Iterator[list[dict]]:
        """Devuelve páginas de eventos con id > last_id, en orden."""
        cols = ", ".join(COLUMNS)
        while True:
            rows = self.query(
                f"select {cols} from events where id > ? order by id limit ?", [last_id, page_size]
            )
            if not rows:
                return
            yield rows
            last_id = rows[-1]["id"]
            if len(rows) < page_size:
                return


def file_pages(path: Path, last_id: int, page_size: int = PAGE_SIZE) -> Iterator[list[dict]]:
    """Fuente alternativa para dev/CI: un JSONL con el mismo esquema que D1."""
    page: list[dict] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            if row["id"] <= last_id:
                continue
            page.append(row)
            if len(page) == page_size:
                yield page
                page = []
    if page:
        yield page


def connect(target: str) -> duckdb.DuckDBPyConnection:
    if target == "dev":
        DEV_PATH.parent.mkdir(exist_ok=True)
        return duckdb.connect(str(DEV_PATH))
    if not os.environ.get("MOTHERDUCK_TOKEN"):
        sys.exit("Falta MOTHERDUCK_TOKEN para el target prod.")
    con = duckdb.connect("md:")
    con.execute(f"create database if not exists {PROD_DATABASE}")
    con.execute(f"use {PROD_DATABASE}")
    return con


def watermark(con: duckdb.DuckDBPyConnection) -> int:
    return con.execute("select coalesce(max(id), 0) from raw.events").fetchone()[0]


def load(con: duckdb.DuckDBPyConnection, pages: Iterable[list[dict]]) -> int:
    """Inserta las páginas en raw.events sin duplicar ids. Devuelve filas nuevas."""
    inserted = 0
    cols = ", ".join(COLUMNS)
    placeholders = ", ".join("?" for _ in COLUMNS)
    con.execute(f"create or replace temp table _batch as select {cols} from raw.events limit 0")
    for page in pages:
        con.execute("delete from _batch")
        con.executemany(
            f"insert into _batch values ({placeholders})",
            [[row.get(c) for c in COLUMNS] for row in page],
        )
        before = con.execute("select count(*) from raw.events").fetchone()[0]
        con.execute(
            f"""
            insert into raw.events ({cols}, _loaded_at)
            select {cols}, current_timestamp from _batch b
            where not exists (select 1 from raw.events e where e.id = b.id)
            """
        )
        inserted += con.execute("select count(*) from raw.events").fetchone()[0] - before
    return inserted


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--target", choices=["dev", "prod"], default="dev")
    parser.add_argument("--from-file", type=Path, help="JSONL local en lugar de la API de D1")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    con = connect(args.target)
    con.execute(RAW_DDL)
    last_id = watermark(con)
    log.info("marca de agua: id > %s", last_id)

    if args.from_file:
        pages = file_pages(args.from_file, last_id)
    else:
        try:
            client = D1Client(
                os.environ["CLOUDFLARE_ACCOUNT_ID"],
                os.environ["D1_DATABASE_ID"],
                os.environ["CLOUDFLARE_API_TOKEN"],
            )
        except KeyError as missing:
            sys.exit(f"Falta la variable de entorno {missing}.")
        pages = client.events_after(last_id)

    n = load(con, pages)
    total = con.execute("select count(*) from raw.events").fetchone()[0]
    log.info("filas nuevas en raw.events: %s (total %s)", n, total)


if __name__ == "__main__":
    main()
