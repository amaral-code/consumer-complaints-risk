import io
import struct
import zipfile

import duckdb
import inflate64
import pytest

from extract import consumidor as c

OLD = list(c.COLUMNS)
NEW = list(c.COLUMNS.values())
ROW = ["S ", "RS", "Pelotas", "F", "entre 31 a 40 anos", "{date}", "9", " Loja X ", "Varejo",
       "Produtos", "Fogão", "Entrega", "Não entrega; atraso", "Internet", "{yes}", "{yes}", "Finalizada avaliada", "Não Resolvida", "1"]


def csv(columns, date, yes, n=30):
    row = ";".join(f'"{v}"' if ";" in v else v for v in ROW).format(date=date, yes=yes)
    return ("\ufeff" + ";".join(columns) + "\n" + (row + "\n") * n).encode("utf-8")


@pytest.mark.parametrize(("columns", "date", "yes"), [(OLD, "2024-07-15", "S"), (NEW, "15/07/2024", "Sim"), (OLD, "45488", "S")])
def test_three_layouts_give_the_same_table(tmp_path, columns, date, yes):
    (tmp_path / "2024-07.csv").write_bytes(csv(columns, date, yes))
    target = tmp_path / "2024-07.parquet"
    assert c.to_parquet(tmp_path / "2024-07.csv", target) == 30
    row = duckdb.sql(f"select distinct data_finalizacao::varchar, nome_fantasia, problema, respondida, tempo_resposta, regiao from '{target.as_posix()}'").fetchall()
    assert row == [("2024-07-15", "Loja X", "Não entrega; atraso", True, 9, "S")]


def test_dates_outside_the_month_stop(tmp_path):
    (tmp_path / "2024-07.csv").write_bytes(csv(OLD, "2024-09-15", "S"))
    with pytest.raises(c.SourceError, match="30 dates outside"):
        c.to_parquet(tmp_path / "2024-07.csv", tmp_path / "2024-07.parquet")
    assert not (tmp_path / "2024-07.parquet").exists()


def test_missing_column_stops(tmp_path):
    (tmp_path / "2024-07.csv").write_bytes(csv(["Outra", *OLD[1:]], "2024-07-15", "S"))
    with pytest.raises(c.SourceError, match="regiao"):
        c.to_parquet(tmp_path / "2024-07.csv", tmp_path / "2024-07.parquet")


def test_deflate64_zip_is_read(tmp_path):
    """Written by hand, because the standard library cannot create one either."""
    body = csv(OLD, "2024-07-15", "S")
    deflater = inflate64.Deflater()
    packed = deflater.deflate(body) + deflater.flush()
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w", zipfile.ZIP_STORED) as z:
        z.writestr("a.csv", packed)
    raw = bytearray(memory.getvalue())
    central = raw.rindex(b"PK\x01\x02")
    raw[8:10] = raw[central + 10:central + 12] = struct.pack("<H", c.DEFLATE64)
    raw[22:26] = raw[central + 24:central + 28] = struct.pack("<I", len(body))
    assert c.read_csv(bytes(raw), tmp_path) == body


def test_months():
    assert c.months("2025-11", "2026-02") == ["2025-11", "2025-12", "2026-01", "2026-02"]


def test_slow_server_is_tried_again():
    class Slow:
        codes = [504, 504, 200]

        def get(self, *_, **__):
            return type("Answer", (), {"status_code": self.codes.pop(0)})()

    assert c.get("http://test", Slow(), wait=0).status_code == 200
    with pytest.raises(c.SourceError, match="HTTP 504"):
        c.get("http://test", type("Down", (), {"get": lambda *_, **__: type("Answer", (), {"status_code": 504})()})(), tries=2, wait=0)
