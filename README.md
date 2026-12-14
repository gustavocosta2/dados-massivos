# Dados Massivos — Microdados do ENEM (2020–2023)

Repositório do trabalho final da disciplina **Processamento de Dados Massivos** (Ciência de Dados e Inteligência Artificial — PUC Minas).

- **Integrantes:** Gustavo Costa e João Paulo
- **Relatório Técnico Final (PDF):** [docs/relatorio_tecnico_enem_2020_2023.pdf](docs/relatorio_tecnico_enem_2020_2023.pdf)
- **Documento de caracterização e proposta:** [docs/caracterizacao_microdados_enem_2020-2023.pdf](docs/caracterizacao_microdados_enem_2020-2023.pdf)
- **Roteiro de etapas:** [docs/ETAPAS.md](docs/ETAPAS.md)

---

## Objetivo do Projeto

Projetar e implementar um pipeline automatizado de Big Data, em arquitetura **Lakehouse**, para ingestão, harmonização e processamento distribuído dos Microdados do ENEM (2020–2023, ~6,88 GB descompactados e 16,58 milhões de registros), visando:

1. Consolidar a evolução da abstenção e do desempenho por área e redação no período pós-pandemia (2020–2023), segmentados por renda, raça/cor, sexo e trajetória escolar.
2. Construir um modelo preditivo distribuído em **Apache Spark (MLlib)** para estimar o risco de ausência dos participantes a partir exclusivamente de variáveis prévias à prova (perfil, escola, local e questionário socioeconômico `Q001–Q025`), identificando os fatores de maior peso.

---

## Arquitetura do Pipeline

```mermaid
flowchart LR
    AF["Apache Airflow (Standalone)"] -.-> ING & SPK & ML

    INEP["ENEM 2020-2023"] --> ING["Ingestao (Python)"]
    ING --> BRZ["MinIO: Bronze"]
    BRZ --> SPK["PySpark (Limpeza e Harmonizacao)"]
    SPK --> SLV["Apache Iceberg + MinIO: Silver"]
    SLV --> SQL["Spark SQL (Agregacoes)"] --> GLD["Apache Iceberg + MinIO: Gold"]
    SLV --> ML["Spark MLlib (Predicao)"] --> GLD
    GLD --> ST["Dashboard (Streamlit)"]

    PG["PostgreSQL (Iceberg JDBC Catalog)"] <--> SLV & GLD
```

### Camadas e Ferramentas

| Camada | Ferramenta | Papel na Arquitetura |
| :--- | :--- | :--- |
| **Orquestração** | Apache Airflow (Standalone) | Dispara e gerencia a DAG ponta a ponta em um único container leve (dependências, *retries* e logs). |
| **Ingestão** | Python (`requests` / `zipfile`) | Automatiza download e extração dos pacotes anuais do INEP para a camada **Bronze**. |
| **Armazenamento e Tabelas** | MinIO (S3 local) + **Apache Iceberg** | Organiza os dados nas camadas *Bronze* (bruto), *Silver* (limpo/harmonizado) e *Gold* (agregações e resultados de ML), com tabelas Iceberg (ACID, *snapshots/time travel* e particionamento por `NU_ANO`). |
| **Catálogo** | Iceberg JDBC Catalog (PostgreSQL) | Gerencia os metadados e ponteiros das tabelas Iceberg (`iceberg.enem_silver.*`, `iceberg.enem_gold.*`) diretamente no PostgreSQL, dispensando Hive Metastore. |
| **Processamento e ML** | Apache Spark (`PySpark`, `Spark SQL`, `MLlib`) | Limpa e harmoniza categorias entre edições, gera agregações analíticas e treina o modelo preditivo de risco de abstenção. |
| **Consumo** | Streamlit | Painel interativo conectado à camada **Gold** para visualização dos indicadores 2020–2023 e fatores de risco. |

### Fluxo Passo a Passo

1. **Ingestão (`Bronze`):** O Airflow dispara a coleta dos CSVs oficiais do INEP e armazena os arquivos brutos sem alterações no bucket `bronze` do MinIO.
2. **Limpeza e Harmonização (`Silver`):** Um job PySpark lê os CSVs da Bronze, trata tipos e encoding, harmoniza códigos que mudam entre edições (como `Q006` e `TP_ANO_CONCLUIU`), cria flags de abstenção e grava a tabela Iceberg `iceberg.enem_silver.participantes` no MinIO com catálogo no PostgreSQL.
3. **Agregações Analíticas (`Gold`):** Um job Spark SQL consulta `iceberg.enem_silver.participantes` e gera tabelas Iceberg agregadas por UF, ano, renda, raça/cor, sexo e rede escolar.
4. **Modelagem Preditiva (`Gold`):** Um job Spark MLlib treina e avalia classificadores (validação temporal: treino em 2020–2022 e teste em 2023) usando apenas atributos anteriores à prova para prever o risco de ausência, salvando métricas e importância das variáveis na camada `gold`.
5. **Consumo (`Streamlit`):** O dashboard lê as tabelas prontas da camada `gold` para exibição interativa.

---

## Como Executar Localmente

```bash
# 1. Subir toda a infraestrutura containerizada
docker compose up -d --build

# 2. Executar a suíte de 53 testes automatizados
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest -v

# 3. Disparar o pipeline completo via Apache Airflow (modo sample ou full)
docker exec enem-airflow airflow dags test enem_lakehouse_pipeline 2026-12-14
# Ou modo full (~6,88 GB / 16,58M registros):
docker exec enem-airflow airflow dags test enem_lakehouse_pipeline 2026-12-15 --conf '{"mode":"full"}'
```

### Serviços e Portas

| Container | Serviço | URL Local |
| :--- | :--- | :--- |
| `enem-streamlit` | Dashboard Analítico e ML | http://localhost:8501 |
| `enem-airflow` | Apache Airflow Standalone | http://localhost:8082 |
| `enem-spark-master` | Spark Master UI | http://localhost:8080 |
| `enem-spark-worker` | Spark Worker UI | http://localhost:8081 |
| `enem-minio` | MinIO Console / API S3 | http://localhost:19001 / `:19000` |
| `enem-postgres` | PostgreSQL (Iceberg JDBC + Airflow) | `localhost:5432` |

---

## Estrutura de Branches

- `master`: versão estável / entregas consolidadas (recebe merge apenas de `develop`).
- `develop`: branch principal de desenvolvimento.

Consulte as regras obrigatórias de branches, commits, Pull Requests e testes de regressão em [AGENTS.md](AGENTS.md).
