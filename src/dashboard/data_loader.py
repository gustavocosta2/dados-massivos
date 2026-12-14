"""Carregador de tabelas da camada Gold (MinIO S3) para o Dashboard Streamlit."""

from __future__ import annotations

import io
import os
from typing import Any

import boto3
import pandas as pd
from botocore.client import BaseClient
from botocore.config import Config

GOLD_TABLES: tuple[str, ...] = (
    "resumo_anual",
    "abstencao_uf_ano",
    "desempenho_renda",
    "desempenho_perfil",
    "desempenho_trajetoria_escolar",
    "ml_metricas",
    "ml_feature_importance",
    "ml_risco_por_uf",
)


def build_gold_s3_client(endpoint_url: str | None = None) -> BaseClient:
    """Cria cliente S3 boto3 apontando para o MinIO."""
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url or os.environ.get("MINIO_ENDPOINT", "http://enem-minio:9000"),
        aws_access_key_id=os.environ.get("MINIO_ROOT_USER", "enem_minio"),
        aws_secret_access_key=os.environ.get("MINIO_ROOT_PASSWORD", "enem_minio_pass"),
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def list_available_modes(s3_client: BaseClient, bucket: str = "gold") -> list[str]:
    """Identifica quais modos ('full', 'sample') ja possuem exports na camada Gold."""
    found: list[str] = []
    for mode in ("full", "sample"):
        resp = s3_client.list_objects_v2(
            Bucket=bucket, Prefix=f"dashboard/{mode}/resumo_anual/", MaxKeys=5
        )
        contents = resp.get("Contents", [])
        if any(obj["Key"].endswith(".parquet") for obj in contents):
            found.append(mode)
    return found


def load_gold_table(
    table_name: str,
    mode: str = "sample",
    bucket: str = "gold",
    s3_client: BaseClient | None = None,
) -> pd.DataFrame:
    """Le todos os arquivos Parquet de uma tabela Gold exportada no MinIO."""
    if table_name not in GOLD_TABLES:
        raise ValueError(f"Tabela Gold desconhecida: {table_name}")
    client = s3_client or build_gold_s3_client()
    prefix = f"dashboard/{mode}/{table_name}/"
    resp: dict[str, Any] = client.list_objects_v2(Bucket=bucket, Prefix=prefix)
    parquet_keys = [
        obj["Key"] for obj in resp.get("Contents", []) if obj["Key"].endswith(".parquet")
    ]
    if not parquet_keys:
        return pd.DataFrame()

    frames = []
    for key in parquet_keys:
        body = client.get_object(Bucket=bucket, Key=key)["Body"].read()
        frames.append(pd.read_parquet(io.BytesIO(body)))
    return pd.concat(frames, ignore_index=True)
