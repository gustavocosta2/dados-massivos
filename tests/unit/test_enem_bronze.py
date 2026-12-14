"""Testes unitarios para a ingestao dos Microdados do ENEM na camada Bronze."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

import pytest

from src.ingestion.enem_bronze import (
    EXPECTED_COLUMN_COUNT,
    REQUIRED_COLUMNS,
    build_bronze_prefix,
    download_zip,
    extract_from_zip,
    get_inep_zip_url,
    parse_args,
    resolve_verify_ssl,
    upload_year_to_bronze,
    validate_csv_header,
)


def _build_valid_header() -> list[str]:
    base = sorted(REQUIRED_COLUMNS)
    extras = [f"COL_EXTRA_{i:02d}" for i in range(EXPECTED_COLUMN_COUNT - len(base))]
    return base + extras


def _create_fake_enem_zip(zip_path: Path, year: int, num_rows: int = 10) -> Path:
    header = _build_valid_header()
    header_line = ";".join(header) + "\n"
    data_lines = [
        ";".join([f"val_{row}_{idx}" for idx in range(EXPECTED_COLUMN_COUNT)]) + "\n"
        for row in range(num_rows)
    ]
    csv_content = (header_line + "".join(data_lines)).encode("latin1")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"DADOS/MICRODADOS_ENEM_{year}.csv", csv_content)
        zf.writestr(f"DICIONARIO/Dicionario_Microdados_Enem_{year}.xlsx", b"fake-xlsx-content")
        zf.writestr("LEIA-ME/leiame.txt", b"ignorar")
    return zip_path


class FakeS3Client:
    """Cliente S3 em memoria para testar uploads na Bronze sem rede."""

    def __init__(self, existing_buckets: list[str] | None = None) -> None:
        self.buckets: set[str] = set(existing_buckets or [])
        self.uploaded_files: dict[tuple[str, str], bytes] = {}
        self.put_objects: dict[tuple[str, str], bytes] = {}

    def list_buckets(self) -> dict[str, Any]:
        return {"Buckets": [{"Name": name} for name in sorted(self.buckets)]}

    def create_bucket(self, Bucket: str) -> None:
        self.buckets.add(Bucket)

    def upload_file(self, Filename: str, Bucket: str, Key: str) -> None:
        self.uploaded_files[(Bucket, Key)] = Path(Filename).read_bytes()

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str = "") -> None:
        self.put_objects[(Bucket, Key)] = Body


def test_get_inep_zip_url_valida_e_rejeita_ano_invalido() -> None:
    assert (
        get_inep_zip_url(2023)
        == "https://download.inep.gov.br/microdados/microdados_enem_2023.zip"
    )
    with pytest.raises(ValueError, match="Ano nao suportado"):
        get_inep_zip_url(2019)


def test_build_bronze_prefix() -> None:
    assert build_bronze_prefix("sample", 2020) == "enem_sample/ano=2020"
    assert build_bronze_prefix("full", 2023) == "enem/ano=2023"
    with pytest.raises(ValueError, match="Modo invalido"):
        build_bronze_prefix("parcial", 2022)


def test_extract_from_zip_modo_sample_e_validacao(tmp_path: Path) -> None:
    zip_path = _create_fake_enem_zip(tmp_path / "microdados_enem_2022.zip", year=2022, num_rows=10)
    out_dir = tmp_path / "extracted"

    csv_path, dict_paths, rows_written = extract_from_zip(
        zip_path=zip_path, year=2022, output_dir=out_dir, sample_rows=4
    )

    assert rows_written == 4
    lines = csv_path.read_text(encoding="latin1").splitlines()
    assert len(lines) == 5  # 1 cabecalho + 4 linhas
    assert len(dict_paths) == 1
    assert dict_paths[0].name == "Dicionario_Microdados_Enem_2022.xlsx"

    cols = validate_csv_header(csv_path)
    assert len(cols) == EXPECTED_COLUMN_COUNT


def test_extract_from_zip_modo_full(tmp_path: Path) -> None:
    zip_path = _create_fake_enem_zip(tmp_path / "microdados_enem_2021.zip", year=2021, num_rows=7)
    csv_path, _, rows_written = extract_from_zip(
        zip_path=zip_path, year=2021, output_dir=tmp_path / "full", sample_rows=None
    )

    assert rows_written is None
    lines = csv_path.read_text(encoding="latin1").splitlines()
    assert len(lines) == 8  # 1 cabecalho + 7 linhas


def test_extract_from_zip_erros(tmp_path: Path) -> None:
    bad_zip = tmp_path / "sem_csv.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("DADOS/OUTRO_ARQUIVO.csv", b"a;b\n1;2\n")

    with pytest.raises(FileNotFoundError):
        extract_from_zip(bad_zip, year=2020, output_dir=tmp_path / "out")

    valid_zip = _create_fake_enem_zip(tmp_path / "valid.zip", year=2020, num_rows=2)
    with pytest.raises(ValueError, match="maior que zero"):
        extract_from_zip(valid_zip, year=2020, output_dir=tmp_path / "out2", sample_rows=0)


def test_validate_csv_header_detecta_problemas(tmp_path: Path) -> None:
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_bytes(b"")
    with pytest.raises(ValueError, match="vazio"):
        validate_csv_header(empty_csv)

    short_csv = tmp_path / "short.csv"
    short_csv.write_text("NU_INSCRICAO;NU_ANO\n1;2020\n", encoding="latin1")
    with pytest.raises(ValueError, match="Esperado 76 colunas"):
        validate_csv_header(short_csv)

    missing_req = tmp_path / "missing_req.csv"
    cols = [f"COL_{i}" for i in range(EXPECTED_COLUMN_COUNT)]
    missing_req.write_text(";".join(cols) + "\n", encoding="latin1")
    with pytest.raises(ValueError, match="Colunas obrigatorias ausentes"):
        validate_csv_header(missing_req)


def test_download_zip_reusa_cache_local_valido(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cached = _create_fake_enem_zip(tmp_path / "microdados_enem_2020.zip", year=2020, num_rows=2)

    def _fail_get(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Nao deveria baixar quando ZIP local valido ja existe")

    monkeypatch.setattr("src.ingestion.enem_bronze.requests.get", _fail_get)
    result = download_zip(year=2020, raw_dir=tmp_path)
    assert result == cached


def test_upload_year_to_bronze_envia_csv_dicionario_e_manifesto(tmp_path: Path) -> None:
    zip_path = _create_fake_enem_zip(tmp_path / "microdados_enem_2023.zip", year=2023, num_rows=5)
    csv_path, dict_paths, rows = extract_from_zip(
        zip_path=zip_path, year=2023, output_dir=tmp_path / "out", sample_rows=3
    )

    fake_s3 = FakeS3Client()
    s3_key, dict_keys = upload_year_to_bronze(
        s3_client=fake_s3,  # type: ignore[arg-type]
        bucket="bronze",
        year=2023,
        mode="sample",
        csv_path=csv_path,
        dictionary_paths=dict_paths,
        columns_count=EXPECTED_COLUMN_COUNT,
        rows_written=rows,
    )

    assert "bronze" in fake_s3.buckets
    assert s3_key == "enem_sample/ano=2023/MICRODADOS_ENEM_2023.csv"
    assert ("bronze", s3_key) in fake_s3.uploaded_files
    assert dict_keys == ("enem_dicionarios/ano=2023/Dicionario_Microdados_Enem_2023.xlsx",)
    assert ("bronze", dict_keys[0]) in fake_s3.uploaded_files

    manifest_raw = fake_s3.put_objects[("bronze", "enem_sample/ano=2023/_manifest.json")]
    manifest = json.loads(manifest_raw.decode("utf-8"))
    assert manifest["year"] == 2023
    assert manifest["mode"] == "sample"
    assert manifest["rows_written"] == 3
    assert manifest["columns_count"] == EXPECTED_COLUMN_COUNT


def test_regressao_verify_ssl_para_servidor_inep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regressao: garante propagacao de --no-verify-ssl e --ca-bundle para requests.get."""
    assert resolve_verify_ssl(None, False) is True
    assert resolve_verify_ssl("/etc/ssl/ca.pem", False) == "/etc/ssl/ca.pem"
    assert resolve_verify_ssl("/etc/ssl/ca.pem", True) is False

    args = parse_args(["--years", "2020", "--no-verify-ssl"])
    assert args.no_verify_ssl is True

    valid_zip_bytes = _create_fake_enem_zip(tmp_path / "src.zip", year=2020, num_rows=1).read_bytes()
    captured: dict[str, Any] = {}

    class FakeResponse:
        headers = {"Content-Length": str(len(valid_zip_bytes))}

        def __enter__(self) -> FakeResponse:
            return self

        def __exit__(self, *exc: Any) -> None:
            return None

        def raise_for_status(self) -> None:
            return None

        def iter_content(self, chunk_size: int = 1024) -> Any:
            yield valid_zip_bytes

    def _fake_get(url: str, *, stream: bool, timeout: int, verify: Any) -> FakeResponse:
        captured["verify"] = verify
        return FakeResponse()

    monkeypatch.setattr("src.ingestion.enem_bronze.requests.get", _fake_get)
    dest = download_zip(year=2020, raw_dir=tmp_path / "raw", verify_ssl=False)
    assert dest.exists()
    assert captured["verify"] is False

