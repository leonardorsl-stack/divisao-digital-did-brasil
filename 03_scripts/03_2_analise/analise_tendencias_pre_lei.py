"""Análise de tendências pré-Lei 15.100/2025 (baseline DiD) usando base longitudinal causal.

Entradas:
    02_dados/02_2_intermediarios/base_longitudinal_causal.parquet

Saídas:
    05_resultados/05_2_figuras/tendencias_pre_lei_2021_2023.png
    05_resultados/05_1_tabelas/teste_tendencias_paralelas_pre_lei.csv
    05_resultados/05_1_tabelas/resumo_tendencias_pre_lei.txt
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import statsmodels.formula.api as smf


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BASE_PATH = PROJECT_ROOT / "02_dados" / "02_2_intermediarios" / "base_longitudinal_causal.parquet"

TAB_DIR = PROJECT_ROOT / "05_resultados" / "05_1_tabelas"
FIG_DIR = PROJECT_ROOT / "05_resultados" / "05_2_figuras"

FIG_PATH = FIG_DIR / "tendencias_pre_lei_2021_2023.png"
TABLE_PATH = TAB_DIR / "teste_tendencias_paralelas_pre_lei.csv"
SUMMARY_PATH = TAB_DIR / "resumo_tendencias_pre_lei.txt"


def parse_numeric_series(series: pd.Series) -> pd.Series:
    """Converte séries numéricas, inclusive formatos com vírgula decimal."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")

    s = series.astype(str).str.strip()
    has_comma = s.str.contains(",", regex=False, na=False)
    has_dot = s.str.contains(".", regex=False, na=False)
    both = has_comma & has_dot

    # Ex.: 1.234,56 -> 1234,56
    s = s.where(~both, s.str.replace(".", "", regex=False))
    # Ex.: 1234,56 -> 1234.56
    s = s.str.replace(",", ".", regex=False)
    return pd.to_numeric(s, errors="coerce")


def classify_hardware_group(df: pd.DataFrame) -> pd.DataFrame:
    """Classifica observações em alto/baixo hardware por mediana nacional anual.

    Nota: com imputação regional, a mediana ano-região pode colapsar em um único grupo.
    """
    out = df.copy()

    med = (
        out.groupby(["ano"], dropna=True)["comp_equiv_por_aluno"]
        .median()
        .rename("mediana_hardware_ano")
        .reset_index()
    )
    out = out.merge(med, on=["ano"], how="left")

    out["grupo_hardware"] = np.where(
        out["comp_equiv_por_aluno"] >= out["mediana_hardware_ano"],
        "Alto hardware",
        "Baixo hardware",
    )
    return out


def prepare_school_type(df: pd.DataFrame) -> pd.DataFrame:
    """Gera estrato de tipo escolar (ou proxy) para visualização."""
    out = df.copy()

    if "tipo_escola_dominante" in out.columns and out["tipo_escola_dominante"].nunique(dropna=True) > 1:
        out["tipo_escola"] = out["tipo_escola_dominante"].fillna("Pública")
    else:
        if "pct_escolas_publicas" in out.columns:
            med_pub = (
                out.groupby(["ano"], dropna=True)["pct_escolas_publicas"]
                .median()
                .rename("mediana_publicas_ano")
                .reset_index()
            )
            out = out.merge(med_pub, on=["ano"], how="left")
            out["tipo_escola"] = np.where(
                out["pct_escolas_publicas"] >= out["mediana_publicas_ano"],
                "Maior predominância pública",
                "Menor predominância pública",
            )
        else:
            out["tipo_escola"] = "Não informado"

    out["tipo_escola"] = out["tipo_escola"].replace({"Publica": "Pública", "Privada": "Privada"})
    out["tipo_escola"] = out["tipo_escola"].fillna("Não informado")
    return out


def weighted_mean(group: pd.DataFrame, value_col: str, weight_col: str) -> float:
    vals = parse_numeric_series(group[value_col])
    w = parse_numeric_series(group[weight_col])
    valid = vals.notna() & w.notna() & (w > 0)
    if valid.sum() == 0:
        return float("nan")
    return float(np.average(vals[valid], weights=w[valid]))


def run_parallel_trends_test(df: pd.DataFrame) -> pd.DataFrame:
    """Teste de tendências paralelas: interação ano*grupo_hardware nas tendências pré."""
    model_df = df.copy()
    model_df = model_df.dropna(subset=["uso_avancado_educativo", "ano", "grupo_hardware", "tipo_escola", "nome_regiao", "PESO"])

    model_df["uso_avancado_educativo"] = parse_numeric_series(model_df["uso_avancado_educativo"])
    model_df["PESO"] = parse_numeric_series(model_df["PESO"])
    model_df = model_df.dropna(subset=["uso_avancado_educativo", "PESO"])
    model_df = model_df[model_df["PESO"] > 0]

    model_df["ano_c"] = model_df["ano"].astype(float) - 2021.0
    model_df["grupo_hardware"] = pd.Categorical(model_df["grupo_hardware"], categories=["Baixo hardware", "Alto hardware"])

    if model_df["grupo_hardware"].nunique(dropna=True) < 2:
        raise ValueError("Sem variação suficiente em grupo_hardware para testar tendências paralelas.")

    formula = "uso_avancado_educativo ~ ano_c * grupo_hardware + C(nome_regiao)"
    if model_df["tipo_escola"].nunique(dropna=True) > 1:
        formula += " + C(tipo_escola)"

    model = smf.wls(formula, data=model_df, weights=model_df["PESO"]).fit(cov_type="HC1")

    rows = []
    for name, coef in model.params.items():
        rows.append(
            {
                "term": name,
                "coef": coef,
                "std_err": model.bse[name],
                "p_value": model.pvalues[name],
                "ci_low": model.conf_int().loc[name, 0],
                "ci_high": model.conf_int().loc[name, 1],
            }
        )

    return pd.DataFrame(rows)


def make_plot(df: pd.DataFrame) -> None:
    sns.set_theme(style="whitegrid")

    grouped = (
        df.groupby(["ano", "nome_regiao", "tipo_escola", "grupo_hardware"], dropna=False)
        .apply(lambda g: weighted_mean(g, "uso_avancado_educativo", "PESO"))
        .reset_index(name="uso_avancado_medio")
    )
    grouped["uso_avancado_medio"] = grouped["uso_avancado_medio"] * 100

    regions_order = ["Norte", "Nordeste", "Sudeste", "Sul", "Centro-Oeste"]
    grouped["nome_regiao"] = pd.Categorical(grouped["nome_regiao"], categories=regions_order, ordered=True)

    g = sns.relplot(
        data=grouped,
        x="ano",
        y="uso_avancado_medio",
        hue="grupo_hardware",
        style="tipo_escola",
        kind="line",
        marker="o",
        col="nome_regiao",
        col_wrap=3,
        height=3.2,
        facet_kws={"sharey": True, "sharex": True},
    )
    g.set_axis_labels("Ano", "Uso avançado/educativo (%)")
    g.set_titles("{col_name}")
    g.figure.suptitle(
        "Tendências pré-tratamento (2021-2023): Uso avançado/educativo\n"
        "Estratificado por tipo de escola e hardware municipal (INEP)",
        y=1.03,
    )
    g.figure.tight_layout()

    FIG_DIR.mkdir(parents=True, exist_ok=True)
    g.figure.savefig(str(FIG_PATH), dpi=300, bbox_inches="tight")
    plt.close(g.figure)


def main() -> None:
    if not BASE_PATH.exists():
        raise FileNotFoundError(f"Base longitudinal não encontrada: {BASE_PATH}")

    df = pd.read_parquet(BASE_PATH)
    required = {"ano", "nome_regiao", "uso_avancado_educativo", "comp_equiv_por_aluno", "PESO"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Base sem colunas necessárias para análise: {missing}")

    df = df[df["ano"].isin([2021, 2022, 2023])].copy()
    df["comp_equiv_por_aluno"] = parse_numeric_series(df["comp_equiv_por_aluno"])
    if "pct_escolas_publicas" in df.columns:
        df["pct_escolas_publicas"] = parse_numeric_series(df["pct_escolas_publicas"])
    df = prepare_school_type(df)
    df = classify_hardware_group(df)

    make_plot(df)
    test_df = run_parallel_trends_test(df)

    TAB_DIR.mkdir(parents=True, exist_ok=True)
    test_df.to_csv(TABLE_PATH, index=False)

    interaction_row = test_df[test_df["term"].str.contains("ano_c:grupo_hardware", regex=False)]
    if not interaction_row.empty:
        p_value = float(interaction_row.iloc[0]["p_value"])
        if np.isnan(p_value):
            interpretation = "Teste inconclusivo (p-valor não estimável; possível colinearidade)."
        else:
            interpretation = (
                "Não rejeita paralelismo (p>=0.05)."
                if p_value >= 0.05
                else "Evidência contra paralelismo (p<0.05)."
            )
    else:
        p_value = float("nan")
        interpretation = "Interação ano*grupo_hardware não encontrada no modelo."

    with SUMMARY_PATH.open("w", encoding="utf-8") as f:
        f.write("Análise de Tendências Pré-Lei (2021-2023)\n")
        f.write("======================================\n")
        f.write(f"Linhas na base: {len(df)}\n")
        f.write(f"Regiões: {sorted(df['nome_regiao'].dropna().unique().tolist())}\n")
        f.write(f"p-valor da interação ano*hardware: {p_value}\n")
        f.write(f"Interpretação: {interpretation}\n")
        f.write("\nObservação metodológica:\n")
        f.write(
            "A classificação pública/privada e o hardware estão no nível municipal agregado na base atual. "
            "Sem chave municipal observável na TIC Domicílios, a maioria dos registros usa imputação regional.\n"
        )

    print("Análise concluída.")
    print(f" - Gráfico: {FIG_PATH}")
    print(f" - Tabela teste: {TABLE_PATH}")
    print(f" - Resumo: {SUMMARY_PATH}")


if __name__ == "__main__":
    main()
