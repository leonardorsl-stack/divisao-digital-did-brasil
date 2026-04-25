"""Cria base longitudinal causal unindo TIC Domicílios (2021-2023) e INEP (Censo Escolar).

Saída principal:
    02_dados/02_2_intermediarios/base_longitudinal_causal.parquet

Observações importantes:
- A TIC Domicílios disponível neste repositório não traz explicitamente o código IBGE do município.
- O script tenta identificar/derivar município a partir de colunas disponíveis.
- Se não houver chave municipal válida, aplica imputação por média regional (ano-região)
  para os indicadores INEP e registra diagnóstico.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "02_dados" / "02_1_brutos"
INTER_DIR = PROJECT_ROOT / "02_dados" / "02_2_intermediarios"
META_DIR = PROJECT_ROOT / "02_dados" / "02_4_metadados"

OUTPUT_BASE = INTER_DIR / "base_longitudinal_causal.parquet"
OUTPUT_DIAG = META_DIR / "linkage_causal_diagnostico.json"

INEP_PANEL_CANDIDATES = [
    INTER_DIR / "inep_administrativo" / "censo_escolar_hardware_municipal_2021_2023.parquet",
    INTER_DIR / "inep_administrativo" / "censo_escolar_hardware_municipal_2021_2023.csv",
]

TIC_YEARS = ["2021", "2022", "2023"]


REGION_MAP = {
    1: "Sudeste",
    2: "Nordeste",
    3: "Sul",
    4: "Norte",
    5: "Centro-Oeste",
}


def load_inep_panel() -> pd.DataFrame:
    for path in INEP_PANEL_CANDIDATES:
        if path.exists():
            if path.suffix.lower() == ".parquet":
                df = pd.read_parquet(path)
            else:
                df = pd.read_csv(path)
            break
    else:
        raise FileNotFoundError(
            "Painel INEP não encontrado. Esperado em: "
            + ", ".join(str(p.relative_to(PROJECT_ROOT)) for p in INEP_PANEL_CANDIDATES)
        )

    required = {
        "co_municipio_ibge",
        "ano",
        "no_regiao",
        "comp_equiv_por_aluno",
        "pct_escolas_lab_informatica",
        "pct_escolas_internet",
        "tipo_escola_dominante",
    }
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Painel INEP sem colunas obrigatórias: {missing}")

    df["ano"] = pd.to_numeric(df["ano"], errors="coerce").astype("Int64")
    df["co_municipio_ibge"] = pd.to_numeric(df["co_municipio_ibge"], errors="coerce").astype("Int64")

    for col in [
        "comp_equiv_por_aluno",
        "pct_escolas_lab_informatica",
        "pct_escolas_internet",
        "pct_escolas_publicas",
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def infer_municipio_from_quest(
    quest_series: pd.Series,
    valid_codes: set[int],
    *,
    min_row_match: float = 0.05,
) -> tuple[pd.Series, dict[str, Any]]:
    """Tenta derivar município por slices de QUEST; retorna NaN se qualidade for baixa."""
    q = quest_series.astype(str).str.replace(r"\.0$", "", regex=True)

    best: dict[str, Any] = {
        "accepted": False,
        "strategy": None,
        "row_match": 0.0,
        "unique_match": 0,
        "unique_total": 0,
    }
    best_values = pd.Series(np.nan, index=quest_series.index, dtype="float64")

    for length in [7, 6]:
        for start in range(0, 4):
            part = q.str[start : start + length]
            num = pd.to_numeric(part, errors="coerce")
            valid_num = num.dropna().astype(int)
            if valid_num.empty:
                continue

            matches = valid_num.isin(valid_codes)
            row_match = float(matches.mean())
            uniq_total = int(valid_num.nunique())
            uniq_match = int(valid_num[matches].nunique())

            if row_match > best["row_match"]:
                best = {
                    "accepted": row_match >= min_row_match,
                    "strategy": f"QUEST[{start}:{start+length}]",
                    "row_match": row_match,
                    "unique_match": uniq_match,
                    "unique_total": uniq_total,
                    "length": length,
                    "start": start,
                }
                best_values = num

    if not best["accepted"]:
        return pd.Series(np.nan, index=quest_series.index, dtype="float64"), best

    return best_values, best


def load_tic_year(year: str, inep_codes_year: set[int]) -> tuple[pd.DataFrame, dict[str, Any]]:
    path = RAW_DIR / "tic_domicilios" / year / f"tic_domicilios_{year}_individuos_base_de_microdados_v1.0.csv"
    if not path.exists():
        raise FileNotFoundError(f"Arquivo TIC Domicílios não encontrado: {path}")

    essential_cols = ["QUEST", "ID_DOMICILIO", "ID_MORADOR", "PESO", "COD_REGIAO_2", "C10_A"]
    available_cols = pd.read_csv(path, sep=";", encoding="latin1", nrows=0, low_memory=False).columns.tolist()
    missing_essential = [c for c in essential_cols if c not in available_cols]
    if missing_essential:
        raise ValueError(f"TIC {year} sem colunas essenciais: {missing_essential}")

    usecols = essential_cols.copy()
    # C5_DISPOSITIVOS: 1=apenas computador, 2=apenas celular, 3=ambos, 4=nenhum
    if "C5_DISPOSITIVOS" in available_cols:
        usecols.append("C5_DISPOSITIVOS")
    # I1A_D preservado para análise de habilidades (planilha), mas fora do outcome
    if "I1A_D" in available_cols:
        usecols.append("I1A_D")

    df = pd.read_csv(path, sep=";", encoding="latin1", usecols=usecols, low_memory=False).copy()

    # Garante presença das colunas auxiliares como NaN quando ausentes
    if "C5_DISPOSITIVOS" not in df.columns:
        df["C5_DISPOSITIVOS"] = np.nan
    if "I1A_D" not in df.columns:
        df["I1A_D"] = np.nan

    df = df[essential_cols + ["C5_DISPOSITIVOS", "I1A_D"]].copy()
    df["ano"] = int(year)

    df["nome_regiao"] = pd.to_numeric(df["COD_REGIAO_2"], errors="coerce").map(REGION_MAP)

    # uso_avancado_educativo: APENAS C10_A (pesquisas/atividades escolares online).
    # I1A_D ("usou fórmula em planilha") foi removido — é habilidade digital,
    # não uso educativo, e sua inclusão criava circularidade com celular_excl.
    df["uso_avancado_educativo"] = (
        pd.to_numeric(df["C10_A"], errors="coerce") == 1
    ).astype(int)

    # celular_excl: acessa internet EXCLUSIVAMENTE pelo celular (C5_DISPOSITIVOS==2)
    # 0=outro dispositivo, 1=só celular, NaN=não-usuário de internet (99/NaN)
    c5 = pd.to_numeric(df["C5_DISPOSITIVOS"], errors="coerce")
    df["celular_excl"] = np.where(c5 == 2, 1, np.where(c5.isin([1, 3]), 0, np.nan))

    municipio_cols_candidates = [
        "CO_MUNICIPIO",
        "COD_MUNICIPIO",
        "CO_MUNICIPIO_IBGE",
        "ID_MUNICIPIO",
    ]
    municipality_col = next((c for c in municipio_cols_candidates if c in df.columns), None)

    diag: dict[str, Any] = {
        "year": year,
        "tic_file": str(path.relative_to(PROJECT_ROOT)),
        "municipality_source": None,
    }

    if municipality_col:
        df["co_municipio_ibge"] = pd.to_numeric(df[municipality_col], errors="coerce")
        diag["municipality_source"] = municipality_col
        diag["municipality_non_null"] = int(df["co_municipio_ibge"].notna().sum())
    else:
        inferred, infer_diag = infer_municipio_from_quest(df["QUEST"], inep_codes_year)
        df["co_municipio_ibge"] = inferred
        diag["municipality_source"] = "QUEST_inference"
        diag["quest_inference"] = infer_diag
        diag["municipality_non_null"] = int(df["co_municipio_ibge"].notna().sum())

    df["co_municipio_ibge"] = pd.to_numeric(df["co_municipio_ibge"], errors="coerce").astype("Int64")
    return df, diag


def save_with_fallback(df: pd.DataFrame, path: Path) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        df.to_parquet(path, index=False)
        return {
            "format": "parquet",
            "path": str(path.relative_to(PROJECT_ROOT)),
        }
    except Exception as exc:  # noqa: BLE001
        csv_path = path.with_suffix(".csv")
        df.to_csv(csv_path, index=False, encoding="utf-8")
        return {
            "format": "csv",
            "path": str(csv_path.relative_to(PROJECT_ROOT)),
            "parquet_error": str(exc),
        }


def build_base(drop_unmatched_after_imputation: bool = False) -> dict[str, Any]:
    inep = load_inep_panel().copy()
    inep["co_municipio_ibge"] = inep["co_municipio_ibge"].astype("Int64")

    inep_codes_by_year = {
        int(year): set(
            inep.loc[inep["ano"] == int(year), "co_municipio_ibge"].dropna().astype(int).unique().tolist()
        )
        for year in TIC_YEARS
    }

    tic_frames: list[pd.DataFrame] = []
    tic_diag: list[dict[str, Any]] = []
    for year in TIC_YEARS:
        frame, diag = load_tic_year(year, inep_codes_by_year[int(year)])
        tic_frames.append(frame)
        tic_diag.append(diag)

    tic = pd.concat(tic_frames, ignore_index=True)

    merge_cols = [
        "co_municipio_ibge",
        "ano",
        "comp_equiv_por_aluno",
        "pct_escolas_lab_informatica",
        "pct_escolas_internet",
        "pct_escolas_publicas",
        "tipo_escola_dominante",
        "no_regiao",
    ]
    inep_merge = inep[merge_cols].drop_duplicates(subset=["co_municipio_ibge", "ano"])

    merged = tic.merge(inep_merge, on=["co_municipio_ibge", "ano"], how="left")
    merged["inep_match_status"] = np.where(
        merged["comp_equiv_por_aluno"].notna(),
        "municipio",
        "missing",
    )

    regional_means = (
        inep.groupby(["ano", "no_regiao"], dropna=True)[
            ["comp_equiv_por_aluno", "pct_escolas_lab_informatica", "pct_escolas_internet", "pct_escolas_publicas"]
        ]
        .mean()
        .reset_index()
    )

    merged = merged.merge(
        regional_means,
        left_on=["ano", "nome_regiao"],
        right_on=["ano", "no_regiao"],
        how="left",
        suffixes=("", "_regional"),
    )

    for col in ["comp_equiv_por_aluno", "pct_escolas_lab_informatica", "pct_escolas_internet", "pct_escolas_publicas"]:
        reg_col = f"{col}_regional"
        missing_mask = merged[col].isna() & merged[reg_col].notna()
        merged.loc[missing_mask, col] = merged.loc[missing_mask, reg_col]
        merged.loc[missing_mask, "inep_match_status"] = "imputacao_regional"

    if "tipo_escola_dominante" in merged.columns and merged["tipo_escola_dominante"].isna().any():
        fallback_tipo = pd.Series(
            np.where(merged.get("pct_escolas_publicas", np.nan) >= 50, "Pública", "Privada"),
            index=merged.index,
        )
        merged["tipo_escola_dominante"] = merged["tipo_escola_dominante"].fillna(fallback_tipo)

    merged.loc[merged["comp_equiv_por_aluno"].isna(), "inep_match_status"] = "sem_dado"

    if drop_unmatched_after_imputation:
        merged = merged[merged["comp_equiv_por_aluno"].notna()].copy()

    cols_drop = [
        "no_regiao",
        "no_regiao_regional",
        "comp_equiv_por_aluno_regional",
        "pct_escolas_lab_informatica_regional",
        "pct_escolas_internet_regional",
        "pct_escolas_publicas_regional",
    ]
    existing_drop = [c for c in cols_drop if c in merged.columns]
    merged = merged.drop(columns=existing_drop)

    output_info = save_with_fallback(merged, OUTPUT_BASE)

    diag_payload = {
        "generated_at": pd.Timestamp.now("UTC").isoformat(),
        "tic_years": TIC_YEARS,
        "tic_diagnostics": tic_diag,
        "rows_output": int(merged.shape[0]),
        "cols_output": int(merged.shape[1]),
        "inep_match_status_counts": merged["inep_match_status"].value_counts(dropna=False).to_dict(),
        "drop_unmatched_after_imputation": bool(drop_unmatched_after_imputation),
        "output": output_info,
    }
    OUTPUT_DIAG.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIAG.write_text(json.dumps(diag_payload, indent=4, ensure_ascii=False), encoding="utf-8")

    return {
        "output": output_info,
        "diag": str(OUTPUT_DIAG.relative_to(PROJECT_ROOT)),
        "shape": merged.shape,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Linkage causal TIC Domicílios + INEP")
    parser.add_argument(
        "--drop-unmatched-after-imputation",
        action="store_true",
        help="Descarta observações sem dados INEP após tentativa de imputação regional.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = build_base(drop_unmatched_after_imputation=args.drop_unmatched_after_imputation)
    print("Base longitudinal gerada com sucesso.")
    print(" - output:", result["output"])
    print(" - diagnóstico:", result["diag"])
    print(" - shape:", result["shape"])


if __name__ == "__main__":
    main()
