"""
Modelo Causal DiD — Infraestrutura de Hardware × Uso Educativo de TIC
Artigo: New Media & Society | TWFE (Two-Way Fixed Effects)

ESTRUTURA DO SCRIPT
-------------------
  ETAPA 1  Carregamento e inspeção rápida (≈5 min)
  ETAPA 2  Engenharia de variáveis: tratamento, pós-período e interação DiD (≈5 min)
  ETAPA 3  Especificação da fórmula e estimação TWFE (≈10 min)
  ETAPA 4  Exportação de resultados e tabela LaTeX (≈5 min)
"""

# ── dependências ─────────────────────────────────────────────────────────────
import warnings
warnings.filterwarnings("ignore")

import pyarrow.parquet as pq
import pandas as pd
import numpy as np
from pathlib import Path

# linearmodels: TWFE via PanelOLS
from linearmodels.panel import PanelOLS
import statsmodels.formula.api as smf   # robustez: OLS com dummies

# ── caminhos ─────────────────────────────────────────────────────────────────
ROOT       = Path(__file__).resolve().parents[2]
DATA_IN    = ROOT / "02_dados/02_2_intermediarios/base_longitudinal_causal.parquet"
TABELAS    = ROOT / "05_resultados/05_1_tabelas"
TABELAS.mkdir(parents=True, exist_ok=True)

# =============================================================================
# ETAPA 1 — CARREGAMENTO E INSPEÇÃO
# =============================================================================
print("\n" + "="*60)
print("ETAPA 1 — Carregamento e inspeção")
print("="*60)

df = pq.read_table(DATA_IN).to_pandas()
print(f"  Shape inicial : {df.shape}")
print(f"  Anos          : {sorted(df['ano'].unique())}")
print(f"  Regiões       : {df['nome_regiao'].unique().tolist()}")
print(f"  Outcome (dist): \n{df['uso_avancado_educativo'].value_counts()}")

# =============================================================================
# ETAPA 2 — ENGENHARIA DE VARIÁVEIS
# =============================================================================
print("\n" + "="*60)
print("ETAPA 2 — Engenharia de variáveis DiD")
print("="*60)

# 2.1  Grupo de tratamento: hardware acima da mediana no ano-base 2021
#      (mediana calculada sobre indivíduos do ano-base para evitar data leakage)
mediana_base = df.loc[df["ano"] == 2021, "comp_equiv_por_aluno"].median()
print(f"\n  Mediana comp/aluno (2021) : {mediana_base:.4f}")

df["grupo_hardware"] = (df["comp_equiv_por_aluno"] > mediana_base).astype(int)

# 2.2  Pós-período: 2023 (ano da coleta pós-intervenção)
#      2021–2022 = pré | 2023 = pós
df["pos_intervencao"] = (df["ano"] == 2023).astype(int)

# 2.3  Interação DiD: grupo × pós
df["did"] = df["grupo_hardware"] * df["pos_intervencao"]

# 2.4  Variável de peso como float (vem como string)
df["PESO"] = df["PESO"].astype(str).str.replace(",", ".").astype(float)

# 2.5  Controles contínuos — normalização z-score para comparabilidade
controles_num = [
    "pct_escolas_lab_informatica",
    "pct_escolas_internet",
    "pct_escolas_publicas",
]
for c in controles_num:
    mu, sd = df[c].mean(), df[c].std()
    df[f"{c}_z"] = (df[c] - mu) / sd

controles_z = [f"{c}_z" for c in controles_num]

print(f"\n  Grupo tratamento (1) : {df['grupo_hardware'].sum():,} obs")
print(f"  Grupo controle  (0) : {(df['grupo_hardware']==0).sum():,} obs")
print(f"  Pós-período     (1) : {df['pos_intervencao'].sum():,} obs")
print(f"\n  Checagem interação DiD:")
print(df.groupby(["grupo_hardware", "pos_intervencao"])["did"].count().unstack())

# 2.6  Agregação region-year para PanelOLS
#      (TIC Domicílios = corte transversal repetido; entidade = região × ano)
agg_dict = {
    "uso_avancado_educativo" : "mean",
    "did"                    : "mean",
    "grupo_hardware"         : "first",
    "pos_intervencao"        : "first",
    **{c: "mean" for c in controles_z},
}
panel = (
    df.groupby(["COD_REGIAO_2", "ano"])
    .agg(agg_dict)
    .reset_index()
    .rename(columns={"COD_REGIAO_2": "entidade", "uso_avancado_educativo": "y"})
)

# índice hierárquico obrigatório para linearmodels
panel = panel.set_index(["entidade", "ano"])
print(f"\n  Panel shape (region×ano) : {panel.shape}")
print(panel)

# =============================================================================
# ETAPA 3 — ESTIMAÇÃO TWFE (Two-Way Fixed Effects)
# =============================================================================
print("\n" + "="*60)
print("ETAPA 3 — Estimação TWFE")
print("="*60)

# ── Modelo 1: DiD simples (sem controles) ────────────────────────────────────
formula_m1 = "y ~ 1 + did + EntityEffects + TimeEffects"
mod1 = PanelOLS.from_formula(formula_m1, data=panel, drop_absorbed=True)
res1 = mod1.fit(cov_type="robust")          # HC robust (n pequeno: 5 regiões)
print("\n--- Modelo 1: DiD simples ---")
print(res1.summary.tables[1])

# ── Modelo 2: DiD com controles ───────────────────────────────────────────────
controles_formula = " + ".join(controles_z)
formula_m2 = f"y ~ 1 + did + {controles_formula} + EntityEffects + TimeEffects"
mod2 = PanelOLS.from_formula(formula_m2, data=panel, drop_absorbed=True)
res2 = mod2.fit(cov_type="robust")
print("\n--- Modelo 2: DiD com controles ---")
print(res2.summary.tables[1])

# ── Modelo 3 (robustez): OLS individual com dummies de região e ano ───────────
#    Usado como check de consistência — erros clusterizados por região
formula_m3 = (
    "uso_avancado_educativo ~ did + grupo_hardware + pos_intervencao"
    f" + {controles_formula}"
    " + C(COD_REGIAO_2) + C(ano)"
)
mod3 = smf.wls(formula_m3, data=df, weights=df["PESO"])
res3 = mod3.fit(cov_type="cluster", cov_kwds={"groups": df["COD_REGIAO_2"]})
print("\n--- Modelo 3 (robustez): WLS individual, cluster-SE por região ---")
tbl3 = res3.summary2().tables[1]
print(tbl3[["Coef.", "Std.Err.", "t", "P>|t|"]].head(6) if "P>|t|" in tbl3.columns
      else tbl3.iloc[:6, :4])

# =============================================================================
# ETAPA 4 — EXPORTAÇÃO
# =============================================================================
print("\n" + "="*60)
print("ETAPA 4 — Exportação")
print("="*60)

# 4.1  Tabela comparativa em CSV
rows = []
for label, res in [("M1_DiD_simples", res1), ("M2_DiD_controles", res2)]:
    row = {
        "modelo"    : label,
        "coef_did"  : res.params["did"],
        "se_did"    : res.std_errors["did"],
        "pval_did"  : res.pvalues["did"],
        "r2_within" : res.rsquared_within,
        "n_obs"     : int(res.nobs),
    }
    rows.append(row)

# Adiciona M3 manualmente
rows.append({
    "modelo"    : "M3_WLS_individual",
    "coef_did"  : res3.params["did"],
    "se_did"    : res3.bse["did"],
    "pval_did"  : res3.pvalues["did"],
    "r2_within" : res3.rsquared,
    "n_obs"     : int(res3.nobs),
})

resultados = pd.DataFrame(rows)
out_csv = TABELAS / "did_resultados_comparativos.csv"
resultados.to_csv(out_csv, index=False, float_format="%.4f")
print(f"\n  CSV salvo em: {out_csv}")
print(resultados.to_string(index=False))

# 4.2  Tabela LaTeX simplificada para o artigo
latex_lines = [
    r"\begin{table}[htbp]",
    r"  \centering",
    r"  \caption{Efeito da Infraestrutura de Hardware sobre Uso Educativo de TIC (DiD--TWFE)}",
    r"  \label{tab:did_twfe}",
    r"  \begin{tabular}{lccc}",
    r"  \hline\hline",
    r"  & M1 DiD simples & M2 DiD + controles & M3 WLS individual \\",
    r"  \hline",
]
for _, row in resultados.iterrows():
    stars = (
        "***" if row["pval_did"] < 0.01
        else "**" if row["pval_did"] < 0.05
        else "*"  if row["pval_did"] < 0.10
        else ""
    )
    latex_lines.append(
        f"  DiD (grupo $\\times$ pós) & {row['coef_did']:.4f}{stars} & & \\\\"
    )
    latex_lines.append(f"  & ({row['se_did']:.4f}) & & \\\\")

latex_lines += [
    r"  \hline",
    r"  Efeitos fixos unidade & Sim & Sim & Sim \\",
    r"  Efeitos fixos tempo   & Sim & Sim & Sim \\",
    r"  \hline\hline",
    r"  \multicolumn{4}{l}{\footnotesize Erros-padrão robustos (HC). "
    r"*** $p<0.01$, ** $p<0.05$, * $p<0.10$}",
    r"  \end{tabular}",
    r"\end{table}",
]

out_tex = TABELAS / "did_tabela_artigo.tex"
out_tex.write_text("\n".join(latex_lines))
print(f"  LaTeX salvo em: {out_tex}")

print("\n✓ Script concluído. Verifique os resultados em 05_resultados/05_1_tabelas/")
