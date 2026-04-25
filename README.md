# Divisão Digital e Hardware Escolar no Brasil — Análise Causal DiD

**Artigo em preparação para:** *New Media & Society*  
**Método:** Diferença em Diferenças (DiD) com Efeitos Fixos Bidimensionais (TWFE)  
**Período:** 2021–2023  
**Status:** Modelos estimados, resultados prontos para escrita do manuscrito

---

## Pergunta de Pesquisa

> A expansão da infraestrutura de hardware escolar (computadores por aluno) aumenta o uso educativo da internet por jovens brasileiros? Esse efeito é heterogêneo para estudantes que dependem exclusivamente do celular em casa?

---

## Achado Central

Para estudantes que acessam a internet **exclusivamente pelo celular** em casa, cruzar o limiar de **0,5 computadores por aluno** nas escolas da região está associado a um aumento de **+3,7 pontos percentuais** no uso educativo da internet (interação DiD × celular: +4,5 p.p., p < 0,001).

Esse resultado é consistente com a teoria da **segunda divisão digital**: a infraestrutura escolar funciona como mecanismo compensatório para desigualdades de dispositivo doméstico.

---

## Estrutura do Repositório

```
divisao_digital_did_brasil/
│
├── 01_documentacao/          # Notas metodológicas, decisões de design
│
├── 02_dados/
│   ├── 02_1_intermediarios/  # base_longitudinal_causal.parquet (TIC × INEP)
│   └── 02_2_metadados/       # Diagnósticos de linkage e fontes INEP
│
├── 03_scripts/
│   ├── 03_1_processamento/
│   │   ├── linkage_causal_final.py   # Constrói base longitudinal TIC × INEP
│   │   └── ingest_inep_adm.py        # Ingestão do Censo Escolar (INEP)
│   │
│   └── 03_2_analise/
│       ├── analise_tendencias_pre_lei.py  # Teste de tendências paralelas (p=0,186)
│       ├── setup_causal_impact.py         # Modelos M1–M4 + Event Study Plot ← PRINCIPAL
│       └── modelo_causal_v1.py            # Versão anterior (mediana; referência)
│
├── 04_manuscrito/
│   ├── 04_1_rascunhos/       # relatorio_completo_artigo.md (base para escrita)
│   └── 04_2_submissao/       # Versão final para New Media & Society
│
└── 05_resultados/
    ├── 05_1_tabelas/         # CSV e LaTeX dos modelos DiD
    └── 05_2_figuras/         # Event Study Plot (Figura 1 do artigo)
```

---

## Fontes de Dados

| Fonte | Descrição | Acesso |
|---|---|---|
| **TIC Domicílios** (CETIC.br) | Microdados individuais 2021–2023 | [cetic.br/pesquisa/domicilios](https://cetic.br/pesquisa/domicilios) |
| **Censo Escolar** (INEP) | Infraestrutura escolar municipal 2021–2023 | [gov.br/inep](https://www.gov.br/inep) |

> Os microdados brutos **não estão incluídos** neste repositório por restrições de tamanho. Ver instruções abaixo para reprodução.

---

## Reprodução

### 1. Instalar dependências

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pyarrow pandas linearmodels statsmodels matplotlib openpyxl
```

### 2. Obter dados brutos

Baixar os microdados TIC Domicílios (2021–2023) em formato CSV do portal CETIC.br e salvar em:
```
02_dados/02_0_brutos/tic_domicilios/<ano>/tic_domicilios_<ano>_individuos_base_de_microdados_v1.0.csv
```

Baixar o Censo Escolar (INEP) para 2021–2023 e processar via:
```bash
python3 03_scripts/03_1_processamento/ingest_inep_adm.py
```

### 3. Construir a base longitudinal

```bash
python3 03_scripts/03_1_processamento/linkage_causal_final.py
# → gera: 02_dados/02_1_intermediarios/base_longitudinal_causal.parquet
```

### 4. Rodar os modelos

```bash
# Teste de tendências paralelas
python3 03_scripts/03_2_analise/analise_tendencias_pre_lei.py

# Modelos M1–M4 + Event Study Plot
python3 03_scripts/03_2_analise/setup_causal_impact.py
```

Outputs gerados em `05_resultados/`.

---

## Modelos Estimados

| Modelo | Especificação | Coef. DiD | p-valor |
|---|---|---|---|
| M1 | TWFE simples (PanelOLS) | +0,017 | 0,387 |
| M2 | TWFE + controles INEP | +0,027 | 0,201 |
| M3 | WLS individual, cluster-SE | –0,012 | <0,001 |
| **M4** | **DiD × celular exclusivo** | **+0,037** | **<0,001** |

---

## Nota de Auditoria

A variável `uso_avancado_educativo` foi reconstruída exclusivamente a partir de **C10_A** ("usou internet para pesquisas/atividades escolares"). A versão original do pipeline incluía I1A_D ("usou fórmula em planilha"), o que criava circularidade com o regressor de dispositivo. A correção foi aplicada em `linkage_causal_final.py` e os achados do M4 sobreviveram à limpeza.

---

## Citação

```
Santos, L. (em preparação). Hardware escolar e divisão digital de segundo nível no Brasil:
uma análise de Diferença em Diferenças (2021–2023). New Media & Society.
```

---

**Licença:** CC BY 4.0 — dados de origem CETIC.br e INEP (domínio público).
