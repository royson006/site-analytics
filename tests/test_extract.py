import json

import duckdb
import httpx

from extract.d1_extract import COLUMNS, RAW_DDL, D1Client, file_pages, load, watermark


def make_row(i: int) -> dict:
    row = dict.fromkeys(COLUMNS)
    row.update(
        id=i,
        received_at=f"2026-11-25T10:00:{i % 60:02d}.000Z",
        event="page_view",
        host="example.test",
        path="/",
        session_id=f"s{i // 3}",
    )
    return row


def fake_d1(rows: list[dict]) -> httpx.Client:
    """Simula la API de D1 respetando 'id > ?' y 'limit ?'."""

    def handler(request: httpx.Request) -> httpx.Response:
        last_id, limit = json.loads(request.content)["params"]
        page = [r for r in rows if r["id"] > last_id][:limit]
        return httpx.Response(200, json={"success": True, "result": [{"results": page}]})

    return httpx.Client(transport=httpx.MockTransport(handler))


def memory_warehouse() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(RAW_DDL)
    return con


def test_paginates_until_exhausted():
    rows = [make_row(i) for i in range(1, 26)]
    client = D1Client("acc", "db", "token", http=fake_d1(rows))
    pages = list(client.events_after(0, page_size=10))
    assert [len(p) for p in pages] == [10, 10, 5]


def test_incremental_and_idempotent():
    rows = [make_row(i) for i in range(1, 8)]
    con = memory_warehouse()
    client = D1Client("acc", "db", "token", http=fake_d1(rows))

    assert load(con, client.events_after(watermark(con), page_size=3)) == 7
    # Segunda corrida: nada nuevo.
    assert load(con, client.events_after(watermark(con), page_size=3)) == 0
    # Llegan dos eventos más: solo se cargan esos.
    rows += [make_row(8), make_row(9)]
    assert load(con, client.events_after(watermark(con), page_size=3)) == 2
    assert watermark(con) == 9


def test_reloading_same_page_does_not_duplicate():
    con = memory_warehouse()
    page = [make_row(1), make_row(2)]
    load(con, [page])
    load(con, [page])
    assert con.execute("select count(*) from raw.events").fetchone()[0] == 2


def test_file_source_respects_watermark(tmp_path):
    path = tmp_path / "events.jsonl"
    path.write_text("\n".join(json.dumps(make_row(i)) for i in range(1, 6)), encoding="utf-8")
    pages = list(file_pages(path, last_id=3))
    assert [r["id"] for p in pages for r in p] == [4, 5]
