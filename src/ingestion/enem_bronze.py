"""Ingestao dos Microdados do ENEM (2020-2023) para a camada Bronze no MinIO."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence

import boto3
import requests
import urllib3
from botocore.client import BaseClient
from botocore.config import Config

INEP_BASE_URL = "https://download.inep.gov.br/microdados"
SUPPORTED_YEARS: tuple[int, ...] = (2020, 2021, 2022, 2023)
EXPECTED_COLUMN_COUNT = 76
REQUIRED_COLUMNS: frozenset[str] = frozenset(
    {
        "NU_INSCRICAO",
        "NU_ANO",
        "TP_FAIXA_ETARIA",
        "TP_SEXO",
        "TP_COR_RACA",
        "TP_ST_CONCLUSAO",
        "TP_ANO_CONCLUIU",
        "TP_ESCOLA",
        "SG_UF_PROVA",
        "TP_PRESENCA_CN",
        "TP_PRESENCA_CH",
        "TP_PRESENCA_LC",
        "TP_PRESENCA_MT",
        "NU_NOTA_CN",
        "NU_NOTA_CH",
        "NU_NOTA_LC",
        "NU_NOTA_MT",
        "NU_NOTA_REDACAO",
        "Q006",
    }
)


@dataclass(frozen=True)
class IngestionResult:
    """Resumo da ingestao de uma edicao do ENEM."""

    year: int
    mode: str
    csv_path: Path
    columns_count: int
    rows_written: int | None
    size_bytes: int
    s3_key: str | None
    dictionary_keys: tuple[str, ...]


def get_inep_zip_url(year: int) -> str:
    """Retorna a URL oficial do pacote ZIP do INEP para a edicao informada."""
    if year not in SUPPORTED_YEARS:
        raise ValueError(f"Ano nao suportado: {year}. Anos validos: {SUPPORTED_YEARS}")
    return f"{INEP_BASE_URL}/microdados_enem_{year}.zip"


def download_zip(
    year: int,
    raw_dir: Path,
    timeout: int = 60,
    chunk_size: int = 1024 * 1024,
    force: bool = False,
    verify_ssl: bool | str = True,
) -> Path:
    """Baixa o ZIP oficial do INEP com cache local e escrita atomica via .part."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    target_path = raw_dir / f"microdados_enem_{year}.zip"

    if target_path.exists() and not force:
        if zipfile.is_zipfile(target_path):
            print(f"[{year}] ZIP local valido encontrado: {target_path}")
            return target_path
        print(f"[{year}] ZIP local invalido/incompleto, baixando novamente...")

    if verify_ssl is False:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        print(
            f"[{year}] Aviso: verificacao TLS desabilitada para download.inep.gov.br "
            "(cadeia intermediaria RNP ICPEdu ausente no servidor)."
        )

    url = get_inep_zip_url(year)
    temp_path = raw_dir / f"microdados_enem_{year}.zip.part"
    print(f"[{year}] Baixando {url} -> {target_path}")

    with requests.get(url, stream=True, timeout=timeout, verify=verify_ssl) as response:
        response.raise_for_status()
        total_bytes = int(response.headers.get("Content-Length", 0))
        downloaded = 0
        last_report = 0

        with temp_path.open("wb") as file_obj:
            for chunk in response.iter_content(chunk_size=chunk_size):
                if not chunk:
                    continue
                file_obj.write(chunk)
                downloaded += len(chunk)
                if total_bytes and (downloaded - last_report) >= 50 * 1024 * 1024:
                    pct = (downloaded / total_bytes) * 100
                    print(f"[{year}] Download: {downloaded / (1024**2):.1f} MB ({pct:.1f}%)")
                    last_report = downloaded

    if not zipfile.is_zipfile(temp_path):
        temp_path.unlink(missing_ok=True)
        raise zipfile.BadZipFile(f"Arquivo baixado para {year} nao e um ZIP valido.")

    temp_path.replace(target_path)
    print(f"[{year}] Download concluido ({target_path.stat().st_size / (1024**2):.1f} MB)")
    return target_path


def find_main_csv_member(zip_file: zipfile.ZipFile, year: int) -> str:
    """Encontra o membro CSV principal dentro do ZIP da edicao."""
    expected_name = f"microdados_enem_{year}.csv"
    for name in zip_file.namelist():
        if Path(name).name.lower() == expected_name:
            return name
    raise FileNotFoundError(
        f"Arquivo principal MICRODADOS_ENEM_{year}.csv nao encontrado no ZIP."
    )


def find_dictionary_members(zip_file: zipfile.ZipFile) -> list[str]:
    """Encontra arquivos de dicionario dentro do pacote ZIP."""
    members: list[str] = []
    for name in zip_file.namelist():
        if name.endswith("/"):
            continue
        lowered = name.lower()
        if "dicion" in lowered and Path(name).suffix.lower() in {".xlsx", ".xls", ".ods", ".csv", ".pdf"}:
            members.append(name)
    return sorted(members)


def validate_csv_header(csv_path: Path, encoding: str = "latin1", sep: str = ";") -> list[str]:
    """Valida cabecalho, quantidade de colunas e colunas obrigatorias do CSV."""
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        raise ValueError(f"CSV inexistente ou vazio: {csv_path}")

    with csv_path.open("r", encoding=encoding, errors="strict") as file_obj:
        first_line = file_obj.readline().strip()

    if not first_line:
        raise ValueError(f"CSV sem cabecalho: {csv_path}")

    columns = [col.strip().strip('"') for col in first_line.split(sep)]
    if len(columns) != EXPECTED_COLUMN_COUNT:
        raise ValueError(
            f"Esperado {EXPECTED_COLUMN_COUNT} colunas em {csv_path.name}, obtido {len(columns)}."
        )

    missing = REQUIRED_COLUMNS - set(columns)
    if missing:
        raise ValueError(f"Colunas obrigatorias ausentes em {csv_path.name}: {sorted(missing)}")

    return columns


def extract_from_zip(
    zip_path: Path,
    year: int,
    output_dir: Path,
    sample_rows: int | None = None,
) -> tuple[Path, list[Path], int | None]:
    """Extrai o CSV principal (completo ou amostra) e os dicionarios do ZIP.

    Em modo amostra (`sample_rows` definido), le em streaming diretamente de dentro
    do ZIP sem precisar descompactar os ~2 GB completos no disco.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    dict_dir = output_dir / "dicionarios"
    dict_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        csv_member = find_main_csv_member(zf, year)
        target_csv = output_dir / f"MICRODADOS_ENEM_{year}.csv"
        rows_written: int | None = None

        if sample_rows is not None:
            if sample_rows <= 0:
                raise ValueError("sample_rows deve ser maior que zero.")
            written = 0
            with zf.open(csv_member, "r") as src, target_csv.open("wb") as dst:
                header = src.readline()
                if not header:
                    raise ValueError(f"Membro CSV vazio no ZIP: {csv_member}")
                dst.write(header)
                for _ in range(sample_rows):
                    line = src.readline()
                    if not line:
                        break
                    dst.write(line)
                    written += 1
            rows_written = written
            print(f"[{year}] Amostra extraida ({written} linhas): {target_csv}")
        else:
            with zf.open(csv_member, "r") as src, target_csv.open("wb") as dst:
                shutil.copyfileobj(src, dst, length=4 * 1024 * 1024)
            print(f"[{year}] CSV completo extraido: {target_csv}")

        extracted_dicts: list[Path] = []
        for member in find_dictionary_members(zf):
            dest_file = dict_dir / Path(member).name
            with zf.open(member, "r") as src, dest_file.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            extracted_dicts.append(dest_file)

    return target_csv, extracted_dicts, rows_written


def build_s3_client(
    endpoint_url: str | None = None,
    access_key: str | None = None,
    secret_key: str | None = None,
) -> BaseClient:
    """Cria cliente boto3 S3 configurado para o MinIO (path-style)."""
    resolved_endpoint = endpoint_url or os.environ.get("MINIO_ENDPOINT", "http://localhost:19000")
    resolved_access = access_key or os.environ.get("MINIO_ROOT_USER", "enem_minio")
    resolved_secret = secret_key or os.environ.get("MINIO_ROOT_PASSWORD", "enem_minio_pass")

    return boto3.client(
        "s3",
        endpoint_url=resolved_endpoint,
        aws_access_key_id=resolved_access,
        aws_secret_access_key=resolved_secret,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def ensure_bucket_exists(s3_client: BaseClient, bucket: str) -> None:
    """Garante que o bucket de destino existe no MinIO."""
    existing = {b["Name"] for b in s3_client.list_buckets().get("Buckets", [])}
    if bucket not in existing:
        s3_client.create_bucket(Bucket=bucket)


def build_bronze_prefix(mode: str, year: int) -> str:
    """Retorna o prefixo particionado na camada Bronze conforme o modo."""
    if mode not in {"sample", "full"}:
        raise ValueError(f"Modo invalido: {mode}. Use 'sample' ou 'full'.")
    dataset = "enem_sample" if mode == "sample" else "enem"
    return f"{dataset}/ano={year}"


def upload_year_to_bronze(
    s3_client: BaseClient,
    bucket: str,
    year: int,
    mode: str,
    csv_path: Path,
    dictionary_paths: Sequence[Path],
    columns_count: int,
    rows_written: int | None,
) -> tuple[str, tuple[str, ...]]:
    """Envia CSV principal, dicionarios e manifesto JSON para a camada Bronze."""
    ensure_bucket_exists(s3_client, bucket)

    prefix = build_bronze_prefix(mode, year)
    csv_key = f"{prefix}/{csv_path.name}"
    print(f"[{year}] Enviando {csv_path.name} -> s3://{bucket}/{csv_key}")
    s3_client.upload_file(str(csv_path), bucket, csv_key)

    dict_keys: list[str] = []
    for dict_path in dictionary_paths:
        dict_key = f"enem_dicionarios/ano={year}/{dict_path.name}"
        s3_client.upload_file(str(dict_path), bucket, dict_key)
        dict_keys.append(dict_key)

    manifest = {
        "year": year,
        "mode": mode,
        "file_name": csv_path.name,
        "s3_key": csv_key,
        "columns_count": columns_count,
        "rows_written": rows_written,
        "size_bytes": csv_path.stat().st_size,
        "dictionary_keys": dict_keys,
        "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    manifest_key = f"{prefix}/_manifest.json"
    s3_client.put_object(
        Bucket=bucket,
        Key=manifest_key,
        Body=json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8"),
        ContentType="application/json",
    )
    print(f"[{year}] Manifesto salvo em s3://{bucket}/{manifest_key}")
    return csv_key, tuple(dict_keys)


def ingest_years(
    years: Iterable[int],
    raw_dir: Path,
    work_dir: Path,
    mode: str = "sample",
    sample_rows: int = 50_000,
    bucket: str = "bronze",
    skip_upload: bool = False,
    force_download: bool = False,
    verify_ssl: bool | str = True,
    s3_client: BaseClient | None = None,
) -> list[IngestionResult]:
    """Executa o fluxo completo de ingestao para as edicoes solicitadas."""
    if mode not in {"sample", "full"}:
        raise ValueError(f"Modo invalido: {mode}. Use 'sample' ou 'full'.")

    client = None if skip_upload else (s3_client or build_s3_client())
    results: list[IngestionResult] = []

    for year in years:
        zip_path = download_zip(
            year=year,
            raw_dir=raw_dir,
            force=force_download,
            verify_ssl=verify_ssl,
        )
        year_dir = work_dir / mode / str(year)
        effective_sample = sample_rows if mode == "sample" else None

        csv_path, dict_paths, rows_written = extract_from_zip(
            zip_path=zip_path,
            year=year,
            output_dir=year_dir,
            sample_rows=effective_sample,
        )
        columns = validate_csv_header(csv_path)

        s3_key: str | None = None
        dict_keys: tuple[str, ...] = ()
        if client is not None:
            s3_key, dict_keys = upload_year_to_bronze(
                s3_client=client,
                bucket=bucket,
                year=year,
                mode=mode,
                csv_path=csv_path,
                dictionary_paths=dict_paths,
                columns_count=len(columns),
                rows_written=rows_written,
            )

        results.append(
            IngestionResult(
                year=year,
                mode=mode,
                csv_path=csv_path,
                columns_count=len(columns),
                rows_written=rows_written,
                size_bytes=csv_path.stat().st_size,
                s3_key=s3_key,
                dictionary_keys=dict_keys,
            )
        )

    return results


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Interpreta argumentos de linha de comando."""
    parser = argparse.ArgumentParser(
        description="Ingestao dos Microdados do ENEM (2020-2023) para a camada Bronze no MinIO."
    )
    parser.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=list(SUPPORTED_YEARS),
        help="Edicoes do ENEM a ingerir (padrao: 2020 2021 2022 2023).",
    )
    parser.add_argument(
        "--mode",
        choices=("sample", "full"),
        default="sample",
        help="Modo de extracao: 'sample' (amostra rapida) ou 'full' (base completa).",
    )
    parser.add_argument(
        "--sample-rows",
        type=int,
        default=50_000,
        help="Quantidade de linhas por ano no modo sample (padrao: 50000).",
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=Path("data/raw"),
        help="Diretorio de cache dos ZIPs do INEP (padrao: data/raw).",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=Path("data/work"),
        help="Diretorio de trabalho para CSVs extraidos (padrao: data/work).",
    )
    parser.add_argument(
        "--bucket",
        default=os.environ.get("BRONZE_BUCKET", "bronze"),
        help="Bucket de destino no MinIO (padrao: bronze).",
    )
    parser.add_argument(
        "--endpoint-url",
        default=None,
        help="Endpoint HTTP do MinIO (padrao: MINIO_ENDPOINT ou http://localhost:19000).",
    )
    parser.add_argument(
        "--skip-upload",
        action="store_true",
        help="Executa apenas download, extracao e validacao local sem enviar ao MinIO.",
    )
    parser.add_argument(
        "--force-download",
        action="store_true",
        help="Forca novo download mesmo que o ZIP ja exista em raw-dir.",
    )
    parser.add_argument(
        "--ca-bundle",
        default=None,
        help="Caminho opcional para arquivo PEM com cadeia CA (ex.: RNP ICPEdu).",
    )
    parser.add_argument(
        "--no-verify-ssl",
        action="store_true",
        help="Desabilita verificacao TLS no download do INEP (quando cadeia intermediaria faltar).",
    )
    return parser.parse_args(argv)


def resolve_verify_ssl(ca_bundle: str | None, no_verify_ssl: bool) -> bool | str:
    """Resolve o parametro verify passado ao requests.get."""
    if no_verify_ssl:
        return False
    if ca_bundle:
        return ca_bundle
    return True


def main(argv: Sequence[str] | None = None) -> None:
    """Ponto de entrada CLI."""
    args = parse_args(argv)
    client = None if args.skip_upload else build_s3_client(endpoint_url=args.endpoint_url)
    verify_ssl = resolve_verify_ssl(args.ca_bundle, args.no_verify_ssl)
    results = ingest_years(
        years=args.years,
        raw_dir=args.raw_dir,
        work_dir=args.work_dir,
        mode=args.mode,
        sample_rows=args.sample_rows,
        bucket=args.bucket,
        skip_upload=args.skip_upload,
        force_download=args.force_download,
        verify_ssl=verify_ssl,
        s3_client=client,
    )
    for item in results:
        print(
            f"[OK] ano={item.year} modo={item.mode} cols={item.columns_count} "
            f"linhas={item.rows_written or 'full'} bytes={item.size_bytes} s3={item.s3_key}"
        )


if __name__ == "__main__":
    main()
