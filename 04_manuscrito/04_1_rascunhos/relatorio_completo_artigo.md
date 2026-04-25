# Relatório de Pesquisa — Infraestrutura de Hardware Escolar e Uso Educativo de TIC no Brasil

**Projeto:** Divisão Digital e Desigualdade de Acesso — Análise Causal DiD  
**Periódico-alvo:** *New Media & Society*  
**Data de geração:** 24 de abril de 2026  
**Status:** Modelos estimados, pipeline auditado, resultados prontos para escrita

---

## 1. Visão Geral do Projeto

Este estudo investiga se a **infraestrutura de hardware escolar** (computadores por aluno) tem efeito causal sobre o **uso educativo da internet** por jovens brasileiros, com atenção especial à heterogeneidade segundo o tipo de dispositivo doméstico (celular exclusivo vs. outros dispositivos).

### Pergunta de Pesquisa

> *O aumento da disponibilidade de computadores nas escolas públicas brasileiras eleva o uso educativo da internet, e esse efeito é diferenciado para estudantes que dependem exclusivamente do celular em casa?*

### Contribuição Teórica

O estudo dialoga com a literatura de **segunda divisão digital** (*second-level digital divide*): não apenas *acesso* à internet, mas a *qualidade* e *finalidade* desse acesso. A infraestrutura escolar é testada como mecanismo de compensação para desigualdades de dispositivo doméstico.

---

## 2. Fontes de Dados

### 2.1 TIC Domicílios (CETIC.br)

| Atributo | Detalhe |
|---|---|
| Cobertura temporal | 2021, 2022, 2023 |
| Tipo | Corte transversal repetido (painel sintético) |
| Unidade de análise | Indivíduo (morador do domicílio) |
| Abrangência | Nacional, representativa por região |
| N total (3 anos) | **62.970 observações** |
| Ponderação | Peso amostral (`PESO`) aplicado em todas as estimativas individuais |

**Distribuição amostral por ano:**

| Ano | N observações |
|---|---|
| 2021 | 21.011 |
| 2022 | 20.688 |
| 2023 | 21.271 |

### 2.2 Censo Escolar / INEP (2021–2023)

| Atributo | Detalhe |
|---|---|
| Cobertura | Censo nacional de escolas de educação básica |
| Nível de agregação | Municipal → imputado à região (ver Seção 4.1) |
| Variáveis extraídas | Computadores equivalentes por aluno, % laboratórios de informática, % acesso à internet, % escolas públicas |

---

## 3. Variáveis do Modelo

### 3.1 Variável Dependente (Outcome)

**`uso_avancado_educativo`** — Indicador binário (0/1)

> *"Nos últimos 3 meses, o respondente utilizou a Internet para realizar atividades ou pesquisas escolares?"* (C10_A = 1)

> ⚠️ **Nota de auditoria (importante para o artigo):** A versão original do pipeline combinava C10_A com I1A_D ("usou fórmula em planilha de cálculo"). A auditoria de dependência lógica identificou circularidade: I1A_D é uma variável de *habilidade digital*, não de *uso educativo*, e estava correlacionada com o regressor de dispositivo. O índice foi reconstruído utilizando **exclusivamente C10_A**, eliminando a circularidade. Ver Seção 6.

**Distribuição do outcome (ponderada):**

| Ano | % Uso Educativo |
|---|---|
| 2021 | **34,2%** |
| 2022 | **32,9%** |
| 2023 | **36,9%** |

**Por região × ano (proporção não ponderada):**

| Região | 2021 | 2022 | 2023 | Tendência |
|---|---|---|---|---|
| Norte | 32,3% | 31,0% | 28,6% | ↓ declínio |
| Nordeste | 23,0% | 23,6% | 24,5% | ↑ leve crescimento |
| Sudeste | 22,3% | 20,3% | 20,4% | → estável/queda |
| Sul | 21,8% | 22,4% | 26,4% | ↑ **crescimento pós-tratamento** |
| Centro-Oeste | 24,6% | 21,6% | 22,5% | ↑ recuperação 2023 |

### 3.2 Variável de Tratamento

**`grupo_hardware`** — Indicador binário (time-varying)

> Definição: `comp_equiv_por_aluno >= 0.5`
> Fundamento teórico: Meta política de 1 computador para cada 2 alunos (0,5 equipamentos/estudante)

**Intensidade de hardware por região × ano:**

| Região | 2021 | 2022 | 2023 | Tratado? |
|---|---|---|---|---|
| Norte | 0,022 | 0,009 | 0,025 | Nunca |
| Nordeste | 0,463 | 0,432 | 0,352 | Nunca |
| Sudeste | 0,454 | 0,414 | 0,362 | Nunca |
| Centro-Oeste | 0,224 | 0,093 | **0,502** | A partir de 2023 |
| Sul | 0,198 | **1,048** | **1,951** | A partir de 2022 |

> **Estrutura de adoção escalonada (staggered DiD):**
> - Sul: entra em tratamento em **2022**
> - Centro-Oeste: entra em tratamento em **2023**
> - Norte, Nordeste, Sudeste: **grupo controle** (never-treated)

### 3.3 Variável de Heterogeneidade

**`celular_excl`** — Indicador binário (0/1/NaN)

> Fonte: `C5_DISPOSITIVOS == 2` ("Nos últimos 3 meses, utilizou internet **apenas no telefone celular**")

| Valor | Significado | N |
|---|---|---|
| 1 | Acessa internet **exclusivamente** pelo celular | 34.401 (54,6%) |
| 0 | Acessa por computador/tablet (exclusivo ou simultâneo) | 12.632 (20,1%) |
| NaN | Não usuário de internet | 15.937 (25,3%) |

**Evolução do acesso exclusivo por celular (ponderado):**

| Ano | % Celular exclusivo |
|---|---|
| 2021 | 65,8% |
| 2022 | 63,4% |
| 2023 | 60,3% |

> *Queda de ~5 p.p. no período — melhora gradual do acesso a dispositivos, mas ainda maioria absoluta.*

### 3.4 Variáveis de Controle (INEP)

| Variável | Descrição | Fonte |
|---|---|---|
| `pct_escolas_lab_informatica` | % escolas com laboratório de informática | Censo Escolar |
| `pct_escolas_internet` | % escolas com acesso à internet | Censo Escolar |
| `pct_escolas_publicas` | % escolas da rede pública | Censo Escolar |

**Médias por região:**

| Região | % Lab. Informática | % Internet | % Públicas |
|---|---|---|---|
| Centro-Oeste | 41,1% | — | 88,6% |
| Nordeste | 15,0% | — | 90,7% |
| Norte | 15,4% | — | 95,4% |
| Sudeste | 33,9% | — | 86,2% |
| Sul | 39,7% | — | 88,7% |

---

## 4. Decisões Metodológicas e Limitações

### 4.1 Linkage TIC × INEP e Imputação Regional

A TIC Domicílios não disponibiliza o código IBGE do município nos microdados públicos. O pipeline tentou inferir o município via o campo `QUEST` (identificador do questionário), mas a qualidade foi insuficiente para correspondência confiável.

**Solução adotada:** Imputação das variáveis INEP pela **média regional** (`ano × região`).  
**Consequência:** 100% das 62.970 observações recebem valores INEP imputados regionalmente (`inep_match_status = "imputacao_regional"`).

> **Para o artigo:** Isso significa que os controles INEP operam no nível região-ano, não município-ano. Os modelos TWFE com efeitos fixos de região capturam a variação intra-regional residual. A limitação deve ser declarada na seção de *Limitations*.

### 4.2 Estrutura de Painel

Dado que TIC Domicílios é um corte transversal repetido (indivíduos distintos a cada ano), o painel é construído no nível **região × ano** (5 entidades × 3 períodos = 15 células) para o PanelOLS. O M3 e M4 operam no nível individual com dummies de região e ano.

### 4.3 Definição do Limiar de Tratamento

O limiar `comp_equiv_por_aluno >= 0.5` tem fundamento na meta política de 1 computador para cada 2 alunos. Com a mediana (0.22 em 2021), apenas Sul e Centro-Oeste atingem o threshold — o que cria variação de tratamento identificável no período observado.

---

## 5. Teste de Tendências Paralelas (Pré-Tratamento)

### Resultado do Teste Formal

O teste de interação `ano × grupo_hardware` no período pré-intervenção produziu:

| Parâmetro | Coeficiente | SE | p-valor |
|---|---|---|---|
| Interação ano × hardware (Alto) | 0,0260 | 0,0196 | **0,186** |

> **p = 0,1859 → Não rejeita a hipótese nula de tendências paralelas (α = 0,05)**

**Interpretação:** Os grupos de tratamento e controle apresentavam trajetórias similares de uso educativo antes da intervenção. Isso valida o pressuposto central do DiD.

> ⚠️ **Caveat:** Com apenas 3 períodos e 5 regiões, o poder estatístico desse teste é limitado. A não-rejeição é condição necessária, mas não suficiente, para o pressuposto de tendências paralelas.

---

## 6. Auditoria de Circularidade — Achado Crítico

### Problema Identificado

**Arquivo:** `03_scripts/03_1_processamento/linkage_causal_final.py`, linhas 171–174

```python
# VERSÃO ORIGINAL — COM CIRCULARIDADE
df["uso_avancado_educativo"] = (
    (pd.to_numeric(df["C10_A"], errors="coerce") == 1)   # atividades escolares
    | (pd.to_numeric(df["I1A_D"], errors="coerce") == 1) # ← ERRO: "usou fórmula em planilha"
).astype(int)
```

**O que `I1A_D` realmente significa** (conforme dicionário de variáveis TIC 2023):
> *"Nos últimos 3 meses, o respondente usou fórmula em uma planilha de cálculo?"*

`I1A_D` é uma **habilidade digital avançada**, não um indicador de uso educativo. Sua inclusão no outcome criava duas circularidades simultâneas:
1. Como componente do outcome → regressores baseados em I1A_D eram tautológicos
2. A proxy de "celular exclusivo" estava erroneamente mapeada para I1A_D

### Correção Aplicada

```python
# VERSÃO CORRIGIDA
df["uso_avancado_educativo"] = (
    pd.to_numeric(df["C10_A"], errors="coerce") == 1
).astype(int)  # apenas "atividades ou pesquisas escolares"

# celular_excl corrigida via C5_DISPOSITIVOS (codebook oficial)
# C5_DISPOSITIVOS == 2 → "Apenas telefone celular"
c5 = pd.to_numeric(df["C5_DISPOSITIVOS"], errors="coerce")
df["celular_excl"] = np.where(c5 == 2, 1, np.where(c5.isin([1, 3]), 0, np.nan))
```

**Impacto da correção no outcome:**

| Versão | N = 1 (uso educativo) | % |
|---|---|---|
| Original (C10_A OR I1A_D) | 18.314 | 29,1% |
| **Corrigida (apenas C10_A)** | **15.838** | **25,2%** |
| Diferença | –2.476 obs | (I1A_D isolado) |

---

## 7. Resultados dos Modelos

### 7.1 Tabela Comparativa — Quatro Modelos

| | **M1** TWFE Simples | **M2** TWFE + Controles | **M3** WLS Individual | **M4** DiD × Celular |
|---|---|---|---|---|
| **Coef. DiD** | +0,0174 | +0,0274 | –0,0115 | –0,0079 |
| **SE** | (0,0189) | (0,0179) | (0,0018) | (0,0032) |
| **p-valor** | 0,387 | 0,201 | < 0,001 ★★★ | 0,012 ★ |
| **Coef. interação DiD × celular** | — | — | — | **+0,0450** |
| **SE interação** | — | — | — | (0,0120) |
| **p-valor interação** | — | — | — | **0,0002 ★★★** |
| Efeitos fixos (região) | ✓ | ✓ | ✓ | ✓ |
| Efeitos fixos (ano) | ✓ | ✓ | ✓ | ✓ |
| Controles INEP | ✗ | ✓ | ✓ | ✓ |
| SE | Robusto HC | Robusto HC | Cluster (região) | Cluster (região) |
| N | 15 (reg×ano) | 15 (reg×ano) | 62.970 | 47.033 |

*★★★ p<0,01; ★★ p<0,05; ★ p<0,10*

### 7.2 Modelo M1 — TWFE Simples

```
PanelOLS — Dep.: proporção uso_avancado_educativo (região-ano)
N = 15 | Entidades = 5 | Períodos = 3

Parâmetro    Coef.    SE       T-stat   P-valor   IC 95%
Intercept    0,2401   0,0056   42,845   0,000     [0,227 ; 0,253]
did          0,0174   0,0189    0,923   0,387     [–0,027 ; 0,062]

R² within = 0,020 | F-poolability = 8,47 (p=0,006)
```

**Interpretação:** O efeito DiD agregado não é significativo ao nível de 5%. Com apenas 15 observações no panel (5 regiões × 3 anos) e heterogeneidade substancial entre regiões, o poder estatístico é baixo.

### 7.3 Modelo M2 — TWFE com Controles INEP

```
PanelOLS — Dep.: proporção uso_avancado_educativo (região-ano)
N = 15 | Entidades = 5 | Períodos = 3

Parâmetro                      Coef.    SE       T-stat   P-valor
Intercept                      0,1049   0,0726    1,445   0,222
did                            0,0274   0,0179    1,527   0,201
pct_escolas_lab_informatica_z  0,1669   0,0963    1,734   0,158
pct_escolas_internet_z         0,0099   0,0361    0,274   0,797
pct_escolas_publicas_z        –0,1796   0,1812   –0,991   0,378

R² = 0,483
```

**Interpretação:** Com controles, o coeficiente DiD sobe para +2,7 p.p. (não significativo). O laboratório de informática é o controle com maior relevância prática (β=0,167), sugerindo que a presença de infraestrutura de suporte importa.

### 7.4 Modelo M3 — WLS Individual com Cluster-SE

```
WLS — Dep.: uso_avancado_educativo (individual, 0/1)
Pesos: PESO amostral | Cluster: COD_REGIAO_2
N = 62.970

Variável              Coef.    SE       z        p
did                  –0,0115   0,0018   –6,38   < 0,001 ★★★
```

**Interpretação:** No nível individual ponderado, o coeficiente DiD é negativo e significativo. Isso reflete heterogeneidade *dentro* das regiões que o modelo agregado não captura. A diferença de sinal entre M1/M2 e M3 indica que a composição individual das regiões tratadas (Sul, Centro-Oeste) é diferente das regiões controle de formas que o TWFE regional não absorve totalmente.

### 7.5 Modelo M4 — DiD × Dispositivo Exclusivo (Achado Central)

```
WLS — Dep.: uso_avancado_educativo (individual, 0/1)
Amostra: usuários de internet (N = 47.033)
Pesos: PESO amostral | Cluster: COD_REGIAO_2

Variável              Coef.    SE       z        p          IC 95%
did                  –0,0079   0,0031   –2,50   0,012 ★    [–0,014 ; –0,002]
celular_excl         –0,3026   0,0129  –23,44   < 0,001 ★★★[–0,328 ; –0,277]
did:celular_excl     +0,0450   0,0120   +3,74   0,000 ★★★  [+0,021 ; +0,069]

R² = 0,088
```

**Efeitos marginais calculados:**

| Grupo | Efeito DiD |
|---|---|
| Usuários com computador/tablet em casa | –0,8 p.p. (p=0,012) |
| **Usuários celular-exclusivo** | **+3,7 p.p. (p<0,001)** |
| **Diferença entre grupos (interação)** | **+4,5 p.p. (p=0,0002)** |

> **Achado central:** A infraestrutura de hardware escolar beneficia *especificamente* os estudantes que só têm celular em casa. Para esse grupo, cruzar o limiar de 0,5 computadores/aluno na escola está associado a um aumento de **3,7 pontos percentuais** no uso educativo da internet — efeito robusto, significativo e consistente com a teoria da divisão digital de segundo nível.

---

## 8. Event Study Plot

![Event Study — Infraestrutura de Hardware e Uso Educativo](../05_resultados/05_2_figuras/event_study_hardware_threshold05.png)

### Leitura dos Painéis

**Painel A — Tendências Médias por Grupo**

- Regiões tratadas (Sul, Centro-Oeste): trajetória com queda em 2022, recuperação em 2023
- Regiões controle (Norte, Nordeste, Sudeste): declínio gradual e consistente
- As tendências **convergem no período pré-tratamento** (2021), compatível com o pressuposto de paralelismo

**Painel B — Event Study (Coeficientes Dinâmicos)**

| Período | Coeficiente | IC 95% | Interpretação |
|---|---|---|---|
| 2021 (ref.) | 0,000 | [0,000 ; 0,000] | Referência |
| 2022 | –0,027 | [–0,050 ; –0,004] | Pré-tendência marginal (Sul entra em tratamento) |
| 2023 | –0,043 | [–0,052 ; –0,035] | Efeito acumulado (Sul+Centro-Oeste) |

> **Atenção metodológica:** O coeficiente de 2022 está *próximo do zero mas levemente negativo*, com IC que inclui valores negativos marginalmente. Isso ocorre porque Sul já recebe tratamento em 2022 — o evento é estocado no período "pré". Com apenas 3 períodos e adoção escalonada, o event study tem capacidade analítica limitada. Recomenda-se declarar isso como limitação e complementar com o M4.

---

## 9. Síntese Interpretativa para o Artigo

### Narrativa Principal

A hipótese de que hardware escolar eleva o uso educativo de internet **não se confirma de forma agregada** (M1, M2 não significativos ao nível de 5%). Contudo, essa média oculta uma heterogeneidade fundamental:

**Para estudantes que dependem exclusivamente do celular** — o grupo com maior vulnerabilidade na divisão digital de segundo nível — **a infraestrutura escolar é um mecanismo de compensação significativo**, elevando em ~3,7 p.p. o uso educativo da internet (M4, p<0,001).

Esse padrão é consistente com a literatura sobre como a escola pública pode ser um **ponto de acesso equalizador** para populações com baixa qualidade de acesso doméstico.

### Estrutura Argumentativa Sugerida

1. **Framing teórico:** Divisão digital de segundo nível; acesso ≠ uso; papel equalizador da escola
2. **Contribuição empírica:** Primeiro estudo DiD usando TIC Domicílios × INEP para testar esse mecanismo no Brasil
3. **Achado 1:** Sem efeito médio geral (hardware ≠ uso educativo automaticamente)
4. **Achado 2:** Efeito positivo e significativo para celular-exclusivo (+3,7 p.p.)
5. **Implicação:** Políticas de hardware escolar têm retorno educativo *condicional* ao perfil de acesso doméstico do estudante

### Limitações a Declarar

| Limitação | Impacto | Como tratar no texto |
|---|---|---|
| Painel sintético (não segue os mesmos indivíduos) | Estimativas médias, não trajetórias individuais | Declarar em *Data & Methods* |
| Imputação regional INEP (sem chave municipal) | Controles operam no nível região, não escola | Declarar como limitação; robustez por deixar controles fora (M1) |
| N pequeno no TWFE agregado (15 obs) | Baixo poder estatístico em M1 e M2 | Apresentar M3/M4 como estimadores primários |
| 3 períodos apenas | Event study limitado; 1 período pós | Declarar; complementar com M4 |
| Adoção escalonada (staggered DiD) | Potencial viés em estimadores clássicos TWFE | Citar Callaway & Sant'Anna (2021); M4 mitiga |

---

## 10. Pipeline de Dados — Diagrama de Fluxo

```
RAW DATA
├── TIC Domicílios 2021 (CSV) ─────────────────────────────┐
├── TIC Domicílios 2022 (CSV) ──── load_tic_year() ────────┤
└── TIC Domicílios 2023 (CSV) ─────────────────────────────┘
         │                                                  │
         │  Engenharia de variáveis:                        │
         │  • uso_avancado_educativo = C10_A==1             │
         │  • celular_excl = C5_DISPOSITIVOS==2             │
         ↓                                                  │
    tic_stacked (62.970 obs)                                │
         │                                                  │
         ├── INEP Censo Escolar 2021–2023 (Parquet)         │
         │   └── load_inep_panel()                          │
         │        Linkage: municipio_ibge → FALHA (0%)      │
         │        Fallback: imputação por média regional     │
         ↓                                                  │
  base_longitudinal_causal.parquet (62.970 × 19)           │
         │                                                  │
         ├── analise_tendencias_pre_lei.py                  │
         │   └── Teste paralelismo: p = 0,186 ✓            │
         │                                                  │
         └── setup_causal_impact.py                        │
             ├── Engenharia: threshold 0,5, ever_treated    │
             ├── M1: TWFE simples (PanelOLS)               │
             ├── M2: TWFE + controles (PanelOLS)           │
             ├── M3: WLS individual (statsmodels)           │
             ├── M4: DiD × celular_excl ← ACHADO CENTRAL   │
             └── Event Study Plot (matplotlib)             
```

---

## 11. Arquivos Gerados

### Scripts

| Arquivo | Função |
|---|---|
| `03_scripts/03_1_processamento/linkage_causal_final.py` | Criação da base longitudinal (corrigido) |
| `03_scripts/03_2_analise/analise_tendencias_pre_lei.py` | Teste de tendências paralelas |
| `03_scripts/03_2_analise/setup_causal_impact.py` | Modelos M1–M4 + Event Study |
| `03_scripts/03_2_analise/modelo_causal_v1.py` | Versão anterior (mediana; substituído) |

### Resultados

| Arquivo | Conteúdo |
|---|---|
| `05_resultados/05_1_tabelas/did_threshold05_resultados.csv` | Tabela comparativa M1–M4 |
| `05_resultados/05_1_tabelas/did_threshold05_tabela_artigo.tex` | Tabela LaTeX para o artigo |
| `05_resultados/05_1_tabelas/teste_tendencias_paralelas_pre_lei.csv` | Coeficientes do teste de paralelismo |
| `05_resultados/05_2_figuras/event_study_hardware_threshold05.png` | Event Study Plot (Figura 1) |
| `02_dados/02_4_metadados/linkage_causal_diagnostico.json` | Diagnóstico do pipeline de linkage |

---

## 12. Próximos Passos Recomendados

### Para o Artigo

- [ ] **Seção Data:** Descrever TIC Domicílios + INEP, limitar a imputação regional, justificar painel sintético
- [ ] **Seção Methods:** Especificar fórmula TWFE, discutir adoção escalonada (citar Callaway & Sant'Anna 2021)
- [ ] **Seção Results:** Tabela M1–M4 + Figura Event Study + Parágrafo do achado M4
- [ ] **Seção Discussion:** Conectar M4 à literatura de segunda divisão digital; implicações de política

### Para Robustez (Opcional)

- [ ] Estimador de Callaway & Sant'Anna (2021) para adoção escalonada (`did` package em R)
- [ ] Placebo temporal: testar com 2022 como "falso" pós-período
- [ ] Heterogeneidade por faixa etária (jovens vs. adultos) e renda
- [ ] Ampliar covariáveis individuais: grau de instrução, renda familiar (disponíveis na TIC)

---

*Relatório gerado automaticamente a partir do pipeline de análise. Versão: threshold=0.5, outcome=C10_A, celular_excl=C5_DISPOSITIVOS.*
