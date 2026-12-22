"""Downloads the monthly complaint files from Consumidor.gov.br and stores them as one Parquet file per month.

The site is slow and often answers 504, so every request is repeated and finished months are not requested again.
"""

import io
import sys
import time
import zipfile
from pathlib import Path

import duckdb
import inflate64
import py7zr
import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SITE = "https://www.consumidor.gov.br/pages/publicacao/externo/"
FIRST, LAST = "2023-12", "2026-11"
DEFLATE64 = 9  # used by Windows for large files; the standard library cannot read it

# names in the files up to 2025 -> names since 2026
COLUMNS = {
    "Região": "regiao", "UF": "uf", "Cidade": "cidade", "Sexo": "sexo", "Faixa Etária": "faixa_etaria", "Data Finalização": "data_finalizacao", "Tempo Resposta": "tempo_resposta",
    "Nome Fantasia": "nome_fantasia", "Segmento de Mercado": "segmento_de_mercado", "Área": "area", "Assunto": "assunto", "Grupo Problema": "grupo_problema", "Problema": "problema",
    "Como Comprou Contratou": "como_comprou_contratou", "Procurou Empresa": "procurou_empresa", "Respondida": "respondida", "Situação": "situacao",
    "Avaliação Reclamação": "avaliacao_reclamacao", "Nota do Consumidor": "nota_do_consumidor",
}


class SourceError(Exception):
    pass


def months(first: str = FIRST, last: str = LAST) -> list[str]:
    y, m = map(int, first.split("-"))
    out = []
    while (name := f"{y}-{m:02d}") <= last:
        out.append(name)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def get(url: str, session=requests, tries: int = 8, wait: float = 5) -> requests.Response:
    problem = ""
    for attempt in range(tries):
        try:
            answer = session.get(url, timeout=180, headers={"User-Agent": "Mozilla/5.0"})
            if answer.status_code == 200:
                return answer
            problem = f"HTTP {answer.status_code}"
        except requests.RequestException as error:
            problem = type(error).__name__
        time.sleep(min(wait * 2**attempt, 120))
    raise SourceError(f"{url}: {problem} after {tries} tries")


def read_csv(content: bytes, folder: Path) -> bytes:
    """The CSV inside the zip, which may be compressed with Deflate64 or be a 7z file."""
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        info = max(z.infolist(), key=lambda i: i.file_size)
        if info.compress_type == DEFLATE64:
            z.fp.seek(info.header_offset)
            header = z.fp.read(30)
            z.fp.seek(int.from_bytes(header[26:28], "little") + int.from_bytes(header[28:30], "little"), 1)
            body = inflate64.Inflater().inflate(z.fp.read(info.compress_size))
        else:
            body = z.read(info)
    if info.filename.lower().endswith(".7z"):
        with py7zr.SevenZipFile(io.BytesIO(body)) as s:
            s.extractall(folder)
        file = max(folder.rglob("*.csv"), key=lambda f: f.stat().st_size)
        body = file.read_bytes()
        file.unlink()
    if len(body) < 1000:
        raise SourceError("file is almost empty")
    return body


def to_parquet(csv: Path, target: Path) -> int:
    """Same columns, dates and yes/no values for every month."""
    con = duckdb.connect()
    source = f"read_csv('{csv.as_posix()}', delim = ';', header = true, all_varchar = true, quote = '\"', strict_mode = false)"
    names = [c[0] for c in con.execute(f"describe select * from {source}").fetchall()]
    renamed = {n: COLUMNS.get(n.strip(), n.strip()) for n in names}
    missing = set(COLUMNS.values()) - set(renamed.values())
    if missing:
        raise SourceError(f"{csv.name}: columns missing: {sorted(missing)}")
    select = ", ".join(f'nullif(trim("{old}"), \'\') as {new}' for old, new in renamed.items() if new in COLUMNS.values())
    con.execute(f"""copy (
        select * replace (
            coalesce(try_strptime(data_finalizacao, '%Y-%m-%d'), try_strptime(data_finalizacao, '%d/%m/%Y'),
                date '1899-12-30' + try_cast(data_finalizacao as int))::date as data_finalizacao, -- July 2024 has Excel day numbers
            try_cast(tempo_resposta as int) as tempo_resposta, try_cast(nota_do_consumidor as int) as nota_do_consumidor,
            left(procurou_empresa, 1) = 'S' as procurou_empresa, left(respondida, 1) = 'S' as respondida)
        from (select {select} from {source})) to '{target.as_posix()}' (format parquet, compression zstd)""")
    rows, bad_dates = con.execute(f"select count(*), count(*) filter (data_finalizacao is null or strftime(data_finalizacao, '%Y-%m') <> '{target.stem}') from '{target.as_posix()}'").fetchone()
    if rows == 0 or bad_dates:
        target.unlink()
        raise SourceError(f"{csv.name}: {rows} rows, {bad_dates} dates outside the month")
    return rows


def main() -> None:
    raw, clean = DATA / "raw", DATA / "clean"
    raw.mkdir(parents=True, exist_ok=True)
    clean.mkdir(exist_ok=True)
    wanted = [m for m in months() if not (clean / f"{m}.parquet").exists()]
    if any(not (raw / f"finalizadas_{m}.zip").exists() for m in wanted):
        listing = {x["nomeArquivo"]: x["codigo"] for x in get(SITE + "publicacoes.json?indicadorTipoPublicacao=2").json()}
    for m in wanted:
        file = raw / f"finalizadas_{m}.zip"
        if not file.exists():
            if file.name not in listing:
                sys.exit(f"{file.name} is not on the site")
            file.write_bytes(get(f"{SITE}{listing[file.name]}/download").content)
            time.sleep(1)
        csv = raw / f"{m}.csv"
        csv.write_bytes(read_csv(file.read_bytes(), raw / "7z"))
        print(m, to_parquet(csv, clean / f"{m}.parquet"), flush=True)
        csv.unlink()


if __name__ == "__main__":
    main()
