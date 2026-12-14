# Etapas do Trabalho — Processamento de Dados Massivos (ENEM 2020–2023)

Documento de acompanhamento das etapas do projeto **Lakehouse + Predição de Abstenção no ENEM (2020–2023)**, desenvolvido por **Gustavo Costa** e **João Paulo**.

> **Pergunta central:** Como a abstenção e o desempenho por área e redação variaram entre 2020–2023 por renda, raça/cor, sexo e trajetória escolar, e quais fatores socioeconômicos prévios mais aumentam o risco de ausência no exame?

---

## Etapa 0 — Definição do Escopo, Objetivo e Arquitetura *(Concluída)*
- [x] Selecionar base pública com volume > 5 GB (`Microdados do ENEM 2020–2023`, ~6,88 GB descompactados e 16,58M registros).
- [x] Refinar o Objetivo Geral e os Objetivos Específicos (análise descritiva + modelo preditivo de risco de abstenção no Spark MLlib).
- [x] Definir a arquitetura Medalhão (*Bronze → Silver → Gold*) com **MinIO**, **Apache Iceberg**, **Apache Spark**, **Apache Airflow (Standalone)** e **Streamlit**.
- [x] Atualizar o documento de caracterização e proposta ([caracterizacao_microdados_enem_2020-2023.pdf](caracterizacao_microdados_enem_2020-2023.pdf)) e o [README.md](../README.md).

---

## Etapa 1 — Infraestrutura Base em Docker *(Concluída)*
- [x] Configurar `docker-compose.yml` com containers nomeados de forma legível (`enem-postgres`, `enem-minio`, `enem-minio-init`, `enem-spark-master`, `enem-spark-worker`, `enem-airflow`).
- [x] Configurar integração Spark + MinIO (`s3a://`) + **Apache Iceberg** (JDBC Catalog no PostgreSQL).
- [x] Adicionar **Apache Airflow** em modo `standalone` (`enem-airflow`) conectado ao PostgreSQL.
- [x] Criar automaticamente os buckets `bronze`, `silver`, `gold` e `warehouse`.
- [x] Validar o ambiente com o *smoke test* do Iceberg ([src/spark/smoke_test_lakehouse.py](../src/spark/smoke_test_lakehouse.py)).

---

## Etapa 2 — Ingestão dos Dados Brutos (Camada Bronze) *(Concluída)*
- [x] Mapear os links/arquivos oficiais dos pacotes do INEP (2020, 2021, 2022 e 2023).
- [x] Implementar script Python de ingestão (download, descompactação e validação de integridade dos CSVs e dicionários).
- [x] Enviar os CSVs brutos (`MICRODADOS_ENEM_ano.csv`) para `s3a://bronze/enem_sample/ano=<ANO>/` (e suporte a `--mode full` em `s3a://bronze/enem/ano=<ANO>/`) no MinIO.
- [x] Gerar uma amostra reduzida local (50 mil linhas por ano) para agilizar desenvolvimento e testes antes da execução completa.
- [x] Adicionar testes unitários e de regressão para a etapa de ingestão.

---

## Etapa 3 — Limpeza, Harmonização e Catálogo Iceberg (Camada Silver) *(Concluída)*
- [x] Comparar os dicionários de 2020 a 2023 para mapear mudanças de categorias (`Q006` em salários mínimos, `TP_ANO_CONCLUIU` por edição, código `6` em `TP_COR_RACA` de 2023 e `TP_ESCOLA`).
- [x] Implementar job PySpark (`bronze -> silver`) para:
  - [x] Tratar *encoding* (`latin1`), separador (`;`), tipagem das colunas e descarte das strings longas de gabarito/respostas (`TX_RESPOSTAS_*`, `TX_GABARITO_*`).
  - [x] Harmonizar as variáveis que mudam entre edições com expressões nativas do Spark (sem UDF Python).
  - [x] Criar flags derivadas de abstenção (`IN_PRESENTE_DIA1`, `IN_PRESENTE_DIA2`, `IN_PRESENTE_TODOS`, `IN_AUSENTE_TOTAL`, `IN_AUSENTE_PARCIAL`, `IN_AUSENTE_QUALQUER`) e médias.
- [x] Gravar os dados limpos como tabela **Apache Iceberg** particionada por `NU_ANO` (`iceberg.enem_silver.participantes_sample` / `participantes`).
- [x] Adicionar testes unitários e de regressão para a harmonização e flags de abstenção.

---

## Etapa 4 — Agregações Analíticas e Machine Learning (Camada Gold) *(Concluída)*

### 4.1 Gold Analítica (`Spark SQL`)
- [x] Calcular taxa de abstenção por ano, UF, dependência administrativa da escola, renda (`Q006`), raça/cor e sexo.
- [x] Calcular estatísticas de desempenho (`CN`, `CH`, `LC`, `MT` e `Redação`) pelos mesmos recortes (apenas sobre presentes).
- [x] Gravar as 5 tabelas agregadas em formato **Apache Iceberg** (`iceberg.enem_gold.resumo_anual`, `abstencao_uf_ano`, `desempenho_renda`, `desempenho_perfil`, `desempenho_trajetoria_escolar`).

### 4.2 Modelo Preditivo de Risco de Abstenção (`Spark MLlib`)
- [x] Selecionar apenas *features* anteriores à prova (perfil, escola, local e `Q001/Q002/Q005/Q006/Q024/Q025`), garantindo ausência de *data leakage* validada por testes automatizados.
- [x] Realizar *split* temporal (treino em **2020–2022**, teste em **2023**).
- [x] Treinar e comparar modelos de classificação binária (`LogisticRegression` vs. `RandomForestClassifier` com balanceamento de peso de classe).
- [x] Avaliar métricas (AUC-ROC, AUC-PR, Accuracy, Precision, Recall, F1) e extrair a importância das variáveis (*Feature Importance*).
- [x] Salvar métricas, importância das variáveis e risco por UF na camada Gold (`iceberg.enem_gold.ml_metricas`, `ml_feature_importance`, `ml_risco_por_uf`).

---

## Etapa 5 — Orquestração (Airflow) e Dashboard (Streamlit) *(Concluída)*
- [x] Implementar a DAG ponta a ponta no `enem-airflow` (`airflow/dags/enem_lakehouse_dag.py`: `ingestao_bronze -> spark_bronze_to_silver -> [spark_gold_analytics, spark_gold_ml]`) com *retries*, dependências, parâmetros (`sample`/`full`) e logs.
- [x] Construir painel interativo em **Streamlit** (`enem-streamlit`, porta `8501`) lendo a camada Gold para exibir evolução 2020–2023, desigualdades, recorte por UF e fatores de risco do modelo MLlib.
- [x] Executar o pipeline completo (`--mode full`) nos dados reais (~6,88 GB / 16.583.001 registros).

---

## Etapa 6 — Relatório Técnico (PDF) e Apresentação Final
- [x] Escrever o **Relatório Técnico em PDF** ([relatorio_tecnico_enem_2020_2023.pdf](relatorio_tecnico_enem_2020_2023.pdf)) contendo:
  - [x] Introdução (contexto da fonte e problema resolvido + link do GitHub);
  - [x] Descrição e caracterização da base (2020–2023);
  - [x] Arquitetura da solução com diagrama e justificativa de cada ferramenta (incluindo o uso de Apache Iceberg com JDBC Catalog no lugar do Hive Metastore e a escolha contra HBase);
  - [x] Explicação detalhada do pipeline e cuidados metodológicos;
  - [x] Problemas encontrados e soluções adotadas;
  - [x] Resultados obtidos (análise descritiva + métricas do modelo nos 16,58M registros) e conclusões.
- [ ] Preparar apresentação de **10 a 15 minutos** para sala de aula.
- [ ] Consolidar entrega na branch `master` via Pull Request a partir de `develop`.

---

## Lembrete dos Critérios de Avaliação
- **Complexidade da solução:** 40%
- **Funcionamento do pipeline:** 20%
- **Qualidade da documentação:** 20%
- **Apresentação:** 20%
