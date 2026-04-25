"""
Setup Causal Impact — Threshold Teórico 0.5 + Event Study + Interação Celular
Artigo: New Media & Society | Infraestrutura de Hardware × Uso Educativo de TIC

ESTRUTURA DO SCRIPT
-------------------
  ETAPA 1  Carregamento e diagnóstico (≈5 min)
  ETAPA 2  Engenharia de variáveis com threshold 0.5 (≈5 min)
  ETAPA 3  Modelos M1, M2, M3 recalculados (≈10 min)
  ETAPA 4  Event Study Plot (≈10 min)
  ETAPA 5  Modelo de interação hardware × celular exclusivo (≈10 min)
  ETAPA 6  Exportação LaTeX / CSV (≈5 min)
"""

# ── dependências ─────────────────────────────────────────────────────────────
import warnings
warnings.filterwarnings("ignore")

import pyarrow.parquet as pq
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from pathlib import Path

from linearmodels.panel import PanelOLS
import statsmodels.formula.api as smf

# ── caminhos ─────────────────────────────────────────────────────────────────
ROOT      = Path(__file__).resolve().parents[2]
DATA_IN   = ROOT / "02_dados/02_2_intermediarios/base_longitudinal_causal.parquet"
TABELAS   = ROOT / "05_resultados/05_1_tabelas"
FIGURAS   = ROOT / "05_resultados/05_2_figuras"
TABELAS.mkdir(parents=True, exist_ok=True)
FIGURAS.mkdir(parents=True, exist_ok=True)

THRESHOLD_HW = 0.5          # meta política: 1 computador para cada 2 alunos

# =============================================================================
# ETAPA 1 — CARREGAMENTO E DIAGNÓSTICO
# =============================================================================
print("\n" + "="*60)
print("ETAPA 1 — Carregamento e diagnóstico")
print("="*60)

df = pq.read_table(DATA_IN).to_pandas()
print(f"  Shape        : {df.shape}")
print(f"  Anos         : {sorted(df['ano'].unique())}")

# Variação temporal do tratamento (crucial para staggered DiD)
print("\n  comp_equiv_por_aluno por região × ano:")
pivot_hw = (
    df.groupby(["nome_regiao", "ano"])["comp_equiv_por_aluno"]
    .first()
    .unstack()
    .round(3)
)
print(pivot_hw)
print(f"\n  THRESHOLD aplicado: {THRESHOLD_HW}")
print("  Regiões tratadas por ano (comp >= 0.5):")
print((pivot_hw >= THRESHOLD_HW).astype(int))

# =============================================================================
# ETAPA 2 — ENGENHARIA DE VARIÁVEIS
# =============================================================================
print("\n" + "="*60)
print("ETAPA 2 — Engenharia de variáveis")
print("="*60)

# 2.1  grupo_hardware: threshold teórico 0.5 (time-varying)
#      adoção escalonada — Sul entra em 2022, Centro-Oeste em 2023
df["grupo_hardware"] = (df["comp_equiv_por_aluno"] >= THRESHOLD_HW).astype(int)

# 2.2  ever_treated: flag permanente para regiões que ALGUM DIA atingem o threshold
#      Sul (5) e Centro-Oeste (1) → ever_treated = 1 | restantes = 0
ever_map = (
    df.groupby("COD_REGIAO_2")["grupo_hardware"]
    .max()
    .rename("ever_treated")
)
df = df.join(ever_map, on="COD_REGIAO_2")

# 2.3  first_treat_year: ano em que a região cruza o threshold pela 1ª vez
first_treat = (
    df[df["grupo_hardware"] == 1]
    .groupby("COD_REGIAO_2")["ano"]
    .min()
    .rename("first_treat_year")
)
df = df.join(first_treat, on="COD_REGIAO_2")
df["first_treat_year"] = df["first_treat_year"].fillna(9999)  # nunca tratado

# 2.4  pos_intervencao: 1 se ano >= first_treat_year (timing individual por região)
df["pos_intervencao"] = (df["ano"] >= df["first_treat_year"]).astype(int)

# 2.5  did: interação principal
df["did"] = df["grupo_hardware"] * df["pos_intervencao"]

# 2.6  evento relativo ao tratamento (para event study)
#      t = ano − first_treat_year | nunca tratado → NaN
df["event_time"] = df["ano"] - df["first_treat_year"]
df.loc[df["first_treat_year"] == 9999, "event_time"] = np.nan

# 2.7  dispositivo_exclusivo_celular (I1A_D == 1)
#      Fonte: C5_DISPOSITIVOS (2=apenas celular, 1=apenas computador, 3=ambos)
#      Já calculado em linkage_causal_final.py — lido diretamente da base.
#      NaN = não-usuário de internet (C5_DISPOSITIVOS 4 ou ausente)

# 2.8  Peso como float
df["PESO"] = df["PESO"].astype(str).str.replace(",", ".").astype(float)

# 2.9  Controles z-score
controles_num = [
    "pct_escolas_lab_informatica",
    "pct_escolas_internet",
    "pct_escolas_publicas",
]
for c in controles_num:
    mu, sd = df[c].mean(), df[c].std()
    df[f"{c}_z"] = (df[c] - mu) / sd
controles_z = [f"{c}_z" for c in controles_num]

print(f"  grupo_hardware=1 : {df['grupo_hardware'].sum():,} obs")
print(f"  grupo_hardware=0 : {(df['grupo_hardware']==0).sum():,} obs")
print(f"\n  Distribuição ever_treated:")
print(df.groupby(["ever_treated", "nome_regiao"])["ano"].count().rename("obs"))
print(f"\n  celular_excl=1   : {(df['celular_excl']==1).sum():,}")
print(f"  celular_excl=0   : {(df['celular_excl']==0).sum():,}")
print(f"  celular_excl=NaN : {df['celular_excl'].isna().sum():,}")

# =============================================================================
# ETAPA 3 — MODELOS M1, M2, M3 (TWFE RECALCULADOS)
# =============================================================================
print("\n" + "="*60)
print("ETAPA 3 — Modelos M1, M2, M3 recalculados (threshold=0.5)")
print("="*60)

# Agregação region-year para PanelOLS
agg_dict = {
    "uso_avancado_educativo": "mean",
    "did"                   : "first",   # binário por região-ano
    "grupo_hardware"        : "first",
    "pos_intervencao"       : "first",
    **{c: "mean" for c in controles_z},
}
panel = (
    df.groupby(["COD_REGIAO_2", "ano"])
    .agg(agg_dict)
    .reset_index()
    .rename(columns={"COD_REGIAO_2": "entidade", "uso_avancado_educativo": "y"})
    .set_index(["entidade", "ano"])
)
print(f"\n  Panel shape: {panel.shape}")
print(panel[["y", "did", "grupo_hardware", "pos_intervencao"]].to_string())

# ── M1: DiD simples ───────────────────────────────────────────────────────────
formula_m1 = "y ~ 1 + did + EntityEffects + TimeEffects"
res1 = PanelOLS.from_formula(formula_m1, data=panel, drop_absorbed=True).fit(
    cov_type="robust"
)
print("\n--- M1: DiD simples (TWFE, threshold=0.5) ---")
print(res1.summary.tables[1])

# ── M2: DiD com controles ─────────────────────────────────────────────────────
controles_formula = " + ".join(controles_z)
formula_m2 = f"y ~ 1 + did + {controles_formula} + EntityEffects + TimeEffects"
res2 = PanelOLS.from_formula(formula_m2, data=panel, drop_absorbed=True).fit(
    cov_type="robust"
)
print("\n--- M2: DiD + controles (TWFE, threshold=0.5) ---")
print(res2.summary.tables[1])

# ── M3: WLS individual com cluster-SE por região ──────────────────────────────
formula_m3 = (
    "uso_avancado_educativo ~ did + grupo_hardware + pos_intervencao"
    f" + {controles_formula}"
    " + C(COD_REGIAO_2) + C(ano)"
)
res3 = smf.wls(formula_m3, data=df, weights=df["PESO"]).fit(
    cov_type="cluster", cov_kwds={"groups": df["COD_REGIAO_2"]}
)
print("\n--- M3: WLS individual, cluster-SE por região (threshold=0.5) ---")
tbl3 = res3.summary2().tables[1]
cols3 = tbl3.columns[:4]
print(tbl3[cols3].head(6))

# =============================================================================
# ETAPA 4 — EVENT STUDY PLOT
# =============================================================================
print("\n" + "="*60)
print("ETAPA 4 — Event Study Plot")
print("="*60)

# Coeficientes dinâmicos: interação ever_treated × dummy_ano
# Referência: ever_treated × 2021 (pre-treatment baseline)
df_es = df.copy()
# Apenas unidades ever-treated (Sul, Centro-Oeste) vs controles puros
# — exclui observações sem variação para identificação limpa
for yr in [2021, 2022, 2023]:
    df_es[f"D{yr}"] = (df_es["ano"] == yr).astype(int)

# OLS com interações year × ever_treated (omitindo 2021 como referência)
formula_es = (
    "uso_avancado_educativo "
    "~ ever_treated:D2022 + ever_treated:D2023"
    " + ever_treated + D2022 + D2023"
    f" + {controles_formula}"
    " + C(COD_REGIAO_2)"
)
res_es = smf.wls(formula_es, data=df_es, weights=df_es["PESO"]).fit(
    cov_type="cluster", cov_kwds={"groups": df_es["COD_REGIAO_2"]}
)

# Extrai coeficientes e ICs para os termos de interação
coef_es = {
    2021: (0.0, 0.0, 0.0),   # referência
    2022: (
        res_es.params["ever_treated:D2022"],
        res_es.conf_int().loc["ever_treated:D2022", 0],
        res_es.conf_int().loc["ever_treated:D2022", 1],
    ),
    2023: (
        res_es.params["ever_treated:D2023"],
        res_es.conf_int().loc["ever_treated:D2023", 0],
        res_es.conf_int().loc["ever_treated:D2023", 1],
    ),
}
years_es  = list(coef_es.keys())
coefs_es  = [v[0] for v in coef_es.values()]
ci_lo_es  = [v[1] for v in coef_es.values()]
ci_hi_es  = [v[2] for v in coef_es.values()]

print(f"\n  Event Study — coeficientes ever_treated × ano:")
for yr in years_es:
    c, lo, hi = coef_es[yr]
    print(f"    {yr}: {c:.4f}  [{lo:.4f}, {hi:.4f}]")

# ── Médias observadas por grupo × ano (para gráfico de tendências) ────────────
means = (
    df.groupby(["ever_treated", "ano"])["uso_avancado_educativo"]
    .mean()
    .reset_index()
)
means_treated = means[means["ever_treated"] == 1].set_index("ano")["uso_avancado_educativo"]
means_control = means[means["ever_treated"] == 0].set_index("ano")["uso_avancado_educativo"]

# ── Plot ──────────────────────────────────────────────────────────────────────
fig, axes = plt.subplots(1, 2, figsize=(12, 5))
fig.suptitle(
    "Infraestrutura de Hardware e Uso Educativo de TIC\n"
    "Análise DiD — Limiar Teórico: comp/aluno ≥ 0.5",
    fontsize=13, fontweight="bold", y=1.01
)

# Painel A: tendências paralelas
ax0 = axes[0]
ax0.plot(means_treated.index, means_treated.values,
         marker="o", linewidth=2, color="#2166ac", label="Regiões tratadas\n(Sul, Centro-Oeste)")
ax0.plot(means_control.index, means_control.values,
         marker="s", linewidth=2, linestyle="--", color="#d6604d",
         label="Regiões controle\n(Norte, Nordeste, Sudeste)")
ax0.axvline(x=2022, color="gray", linestyle=":", linewidth=1.2, label="Início tratamento (Sul)")
ax0.axvline(x=2023, color="gray", linestyle="-.", linewidth=1.2, label="Tratamento pleno")
ax0.set_title("(A) Tendências Médias por Grupo", fontsize=11)
ax0.set_ylabel("Uso Avançado Educativo (proporção)")
ax0.set_xlabel("Ano")
ax0.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1, decimals=1))
ax0.set_xticks([2021, 2022, 2023])
ax0.legend(fontsize=8, framealpha=0.9)
ax0.grid(axis="y", alpha=0.3)

# Painel B: event study coefficients
ax1 = axes[1]
ax1.axhline(0, color="black", linewidth=0.8, linestyle="--")
ax1.axvline(x=2021.5, color="gray", linestyle=":", linewidth=1.0, alpha=0.7,
            label="Início tratamento escalonado")
yerr_lo = [c - lo for c, lo, hi in coef_es.values()]
yerr_hi = [hi - c for c, lo, hi in coef_es.values()]
ax1.errorbar(
    years_es, coefs_es,
    yerr=[yerr_lo, yerr_hi],
    fmt="o", color="#2166ac", capsize=5, linewidth=2, markersize=7,
    label="Coef. DiD dinâmico (95% IC)"
)
# Marca a referência
ax1.scatter([2021], [0], color="#2166ac", zorder=5, s=60)
ax1.annotate("Ref. (2021)", xy=(2021, 0), xytext=(2021.05, 0.005), fontsize=8, color="gray")
ax1.set_title("(B) Event Study — Efeitos Dinâmicos", fontsize=11)
ax1.set_ylabel("Δ Uso Avançado Educativo\n(ever-treated vs. controle)")
ax1.set_xlabel("Ano")
ax1.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1, decimals=1))
ax1.set_xticks([2021, 2022, 2023])
ax1.legend(fontsize=8)
ax1.grid(axis="y", alpha=0.3)

plt.tight_layout()
fig_path = FIGURAS / "event_study_hardware_threshold05.png"
plt.savefig(fig_path, dpi=150, bbox_inches="tight")
plt.close()
print(f"\n  Figura salva em: {fig_path}")

# =============================================================================
# ETAPA 5 — MODELO DE INTERAÇÃO: hardware × celular_excl
# =============================================================================
print("\n" + "="*60)
print("ETAPA 5 — Interação grupo_hardware × celular_excl")
print("="*60)

# Subset: apenas quem usa internet (exclui I1A_D==99)
df_cel = df[df["celular_excl"].notna()].copy()
print(f"  N após filtro internet-users: {len(df_cel):,}")

# Modelo M4: did × celular_excl (heterogeneidade por tipo de dispositivo)
formula_m4 = (
    "uso_avancado_educativo "
    "~ did + celular_excl + did:celular_excl"
    " + grupo_hardware + pos_intervencao"
    f" + {controles_formula}"
    " + C(COD_REGIAO_2) + C(ano)"
)
res4 = smf.wls(formula_m4, data=df_cel, weights=df_cel["PESO"]).fit(
    cov_type="cluster", cov_kwds={"groups": df_cel["COD_REGIAO_2"]}
)
print("\n--- M4: DiD × celular_excl (WLS, cluster-SE) ---")
tbl4 = res4.summary2().tables[1]
vars_interesse = ["did", "celular_excl", "did:celular_excl", "grupo_hardware", "pos_intervencao"]
mask = [v for v in vars_interesse if v in tbl4.index]
print(tbl4.loc[mask, tbl4.columns[:4]])

# Interpretação marginal
coef_did      = res4.params.get("did", np.nan)
coef_cel      = res4.params.get("celular_excl", np.nan)
coef_interac  = res4.params.get("did:celular_excl", np.nan)
print(f"\n  Efeito DiD para NÃO-celular-exclusivo : {coef_did:.4f}")
print(f"  Efeito DiD para celular-exclusivo     : {coef_did + coef_interac:.4f}")
print(f"  Diferença (interação)                 : {coef_interac:.4f}")

# =============================================================================
# ETAPA 6 — EXPORTAÇÃO COMPARATIVA
# =============================================================================
print("\n" + "="*60)
print("ETAPA 6 — Exportação comparativa")
print("="*60)

def extract_did(res, label, did_key="did", inter_key=None):
    row = {
        "modelo"      : label,
        "coef_did"    : res.params.get(did_key, np.nan),
        "se_did"      : res.bse.get(did_key, np.nan),
        "pval_did"    : res.pvalues.get(did_key, np.nan),
        "coef_interac": res.params.get(inter_key, np.nan) if inter_key else np.nan,
        "se_interac"  : res.bse.get(inter_key, np.nan) if inter_key else np.nan,
        "pval_interac": res.pvalues.get(inter_key, np.nan) if inter_key else np.nan,
        "n_obs"       : int(res.nobs),
    }
    return row

# M1 e M2 vêm de PanelOLS (interface diferente)
def extract_panel(res, label):
    return {
        "modelo"      : label,
        "coef_did"    : res.params["did"],
        "se_did"      : res.std_errors["did"],
        "pval_did"    : res.pvalues["did"],
        "coef_interac": np.nan,
        "se_interac"  : np.nan,
        "pval_interac": np.nan,
        "n_obs"       : int(res.nobs),
    }

rows = [
    extract_panel(res1, "M1_TWFE_simples"),
    extract_panel(res2, "M2_TWFE_controles"),
    extract_did(res3,   "M3_WLS_individual"),
    extract_did(res4,   "M4_DiD_x_celular", inter_key="did:celular_excl"),
]
resultados = pd.DataFrame(rows)

out_csv = TABELAS / "did_threshold05_resultados.csv"
resultados.to_csv(out_csv, index=False, float_format="%.4f")
print(f"\n  CSV salvo: {out_csv}")
print(resultados.to_string(index=False))

# ── Tabela LaTeX ──────────────────────────────────────────────────────────────
def stars(p):
    return "^{***}" if p < 0.01 else "^{**}" if p < 0.05 else "^{*}" if p < 0.10 else ""

lines = [
    r"\begin{table}[htbp]",
    r"  \centering",
    r"  \caption{Efeito da Infraestrutura de Hardware sobre Uso Educativo de TIC"
    r"  (DiD--TWFE, limiar $\geq 0.5$)}",
    r"  \label{tab:did_threshold05}",
    r"  \begin{tabular}{lcccc}",
    r"  \hline\hline",
    r"  & M1 TWFE & M2 TWFE & M3 WLS & M4 Interação \\",
    r"  & simples & controles & individual & hw$\times$celular \\",
    r"  \hline",
]

# Linha DiD
did_vals = [
    f"${r['coef_did']:.4f}{stars(r['pval_did'])}$" for _, r in resultados.iterrows()
]
lines.append("  DiD & " + " & ".join(did_vals) + r" \\")
se_vals = [f"$({r['se_did']:.4f})$" for _, r in resultados.iterrows()]
lines.append("      & " + " & ".join(se_vals) + r" \\")

# Linha interação
inter_row = resultados.iloc[3]
lines.append(r"  DiD$\times$celular & & & & "
             f"${inter_row['coef_interac']:.4f}{stars(inter_row['pval_interac'])}$"
             r" \\")
lines.append(r"   & & & & "
             f"$({inter_row['se_interac']:.4f})$"
             r" \\")

lines += [
    r"  \hline",
    r"  EF Unidade (região) & Sim & Sim & Sim & Sim \\",
    r"  EF Tempo (ano)      & Sim & Sim & Sim & Sim \\",
    r"  Controles INEP      & Não & Sim & Sim & Sim \\",
    r"  \hline",
]
obs_vals = " & ".join(str(r["n_obs"]) for _, r in resultados.iterrows())
lines.append(f"  $N$ & {obs_vals} " + r"\\")
lines += [
    r"  \hline\hline",
    r"  \multicolumn{5}{l}{\footnotesize Erros-padrão robustos (HC / cluster por região). "
    r"$^{***}p<0.01$, $^{**}p<0.05$, $^{*}p<0.10$.} \\",
    r"  \multicolumn{5}{l}{\footnotesize Limiar teórico: comp./aluno $\geq 0.5$. "
    r"Tratamento escalonado: Sul (2022), Centro-Oeste (2023).} \\",
    r"  \end{tabular}",
    r"\end{table}",
]

out_tex = TABELAS / "did_threshold05_tabela_artigo.tex"
out_tex.write_text("\n".join(lines))
print(f"  LaTeX salvo: {out_tex}")

print("\n✓ setup_causal_impact.py concluído.")
print(f"  Figura : {FIGURAS}/event_study_hardware_threshold05.png")
print(f"  CSV    : {TABELAS}/did_threshold05_resultados.csv")
print(f"  LaTeX  : {TABELAS}/did_threshold05_tabela_artigo.tex")
