"""Ingestão de dados administrativos do INEP (fallback para ausência de microdados TIC Educação).

Uso (batch por arquivo de fontes):
    python 03_scripts/03_1_processamento/ingest_inep_adm.py \
        --sources-file 02_dados/02_4_metadados/inep_fontes_2021_2023_template.json

Uso (fonte única):
    python 03_scripts/03_1_processamento/ingest_inep_adm.py \
        --dataset censo_escolar --year 2023 \
        --url https://download.inep.gov.br/microdados/microdados_censo_escolar_2023.zip

O script usa:
- requests: download HTTP
- pandas: leitura/validação inicial de arquivos tabulares
"""

from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests
import urllib3


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_BASE_DIR = PROJECT_ROOT / "02_dados" / "02_1_brutos" / "inep_administrativo"
TMP_DIR = RAW_BASE_DIR / "tmp"
INTERMEDIATE_BASE_DIR = PROJECT_ROOT / "02_dados" / "02_2_intermediarios" / "inep_administrativo"
MANIFEST_PATH = RAW_BASE_DIR / "data_manifest_inep.json"

TABULAR_EXTENSIONS = {".csv", ".txt", ".xlsx", ".xls", ".parquet"}


def ensure_dirs() -> None:
    RAW_BASE_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    INTERMEDIATE_BASE_DIR.mkdir(parents=True, exist_ok=True)


def load_manifest() -> dict[str, Any]:
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {}


def save_manifest(manifest: dict[str, Any]) -> None:
    MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )


def sanitize_download_name(url: str, fallback_name: str) -> str:
    """Gera um nome de arquivo previsível a partir da URL."""
    tail = url.split("/")[-1].split("?")[0].strip()
    return tail or fallback_name


def stream_download(
    url: str,
    target_path: Path,
    *,
    verify_ssl: bool = True,
    timeout: int = 180,
) -> int:
    """Baixa arquivo com requests em modo stream. Retorna bytes escritos."""
    headers = {"User-Agent": "tic-humanidades-digitais/1.0"}

    if not verify_ssl:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    with requests.get(
        url,
        stream=True,
        timeout=timeout,
        headers=headers,
        verify=verify_ssl,
    ) as response:
        response.raise_for_status()
        with target_path.open("wb") as f:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)

    return target_path.stat().st_size


def extract_tabular_files(zip_path: Path, destination_dir: Path) -> list[Path]:
    """Extrai apenas arquivos tabulares de um ZIP para destino bruto."""
    extracted: list[Path] = []
    destination_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue

            member_path = Path(member.filename)
            if member_path.suffix.lower() not in TABULAR_EXTENSIONS:
                continue

            zf.extract(member, destination_dir)
            extracted.append(destination_dir / member.filename)

    return extracted


def copy_if_tabular(file_path: Path, destination_dir: Path) -> list[Path]:
    """Copia arquivo para destino bruto quando já vem em formato tabular."""
    destination_dir.mkdir(parents=True, exist_ok=True)
    if file_path.suffix.lower() not in TABULAR_EXTENSIONS:
        return []

    target = destination_dir / file_path.name
    shutil.copy2(file_path, target)
    return [target]


def select_preview_file(extracted_tabular: list[Path], dataset: str) -> Path | None:
    """Seleciona arquivo mais útil para preview (prioriza microdados CSV)."""
    if not extracted_tabular:
        return None

    if dataset == "censo_escolar":
        for path in extracted_tabular:
            name = path.name.lower()
            if path.suffix.lower() == ".csv" and "microdados_ed_basica" in name:
                return path

    for path in extracted_tabular:
        if path.suffix.lower() in {".csv", ".txt"}:
            return path

    return extracted_tabular[0]


def save_dataframe_with_fallback(df: pd.DataFrame, parquet_path: Path) -> dict[str, Any]:
    """Salva DataFrame em parquet quando possível; caso contrário, salva CSV."""
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        df.to_parquet(parquet_path, index=False)
        return {
            "format": "parquet",
            "path": str(parquet_path.relative_to(PROJECT_ROOT)),
        }
    except Exception as exc:  # noqa: BLE001
        csv_path = parquet_path.with_suffix(".csv")
        df.to_csv(csv_path, index=False, encoding="utf-8")
        return {
            "format": "csv",
            "path": str(csv_path.relative_to(PROJECT_ROOT)),
            "parquet_error": str(exc),
        }


def read_preview_with_pandas(file_path: Path, sep: str, encoding: str, nrows: int) -> pd.DataFrame:
    """Lê prévia de dados com pandas para validar ingestão."""
    suffix = file_path.suffix.lower()

    if suffix in {".csv", ".txt"}:
        encodings_to_try = [encoding, "utf-8", "latin1"]
        last_error: Exception | None = None
        for candidate_encoding in encodings_to_try:
            try:
                return pd.read_csv(
                    file_path,
                    sep=sep,
                    encoding=candidate_encoding,
                    nrows=nrows,
                    low_memory=False,
                )
            except Exception as exc:  # noqa: PERF203
                last_error = exc
        raise RuntimeError(f"Falha ao ler CSV/TXT ({file_path.name}): {last_error}")

    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(file_path, nrows=nrows)

    if suffix == ".parquet":
        return pd.read_parquet(file_path).head(nrows)

    raise ValueError(f"Formato tabular não suportado para leitura de preview: {suffix}")


def write_preview_outputs(
    df_preview: pd.DataFrame,
    dataset: str,
    year: str,
    source_stem: str,
) -> dict[str, Any]:
    """Salva prévia em parquet + schema em JSON no estágio intermediário."""
    out_dir = INTERMEDIATE_BASE_DIR / dataset / year
    out_dir.mkdir(parents=True, exist_ok=True)

    preview_parquet_path = out_dir / f"{source_stem}_preview.parquet"
    schema_json_path = out_dir / f"{source_stem}_schema_preview.json"

    preview_file = save_dataframe_with_fallback(df_preview, preview_parquet_path)

    schema_payload = {
        "rows_preview": int(df_preview.shape[0]),
        "columns_preview": int(df_preview.shape[1]),
        "column_names": list(df_preview.columns),
        "dtypes": {col: str(dtype) for col, dtype in df_preview.dtypes.items()},
    }
    schema_json_path.write_text(
        json.dumps(schema_payload, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    return {
        "preview_file": preview_file,
        "schema_json": str(schema_json_path.relative_to(PROJECT_ROOT)),
    }


def aggregate_censo_hardware(csv_path: Path, year: str) -> dict[str, Any]:
    """Agrega indicadores de hardware/internet/laboratório por município (IBGE)."""
    base_cols = {
        "CO_MUNICIPIO",
        "CO_REGIAO",
        "NO_REGIAO",
        "TP_DEPENDENCIA",
        "QT_MAT_BAS",
        "QT_COMP_ALUNO",
        "QT_COMP_PORTATIL_ALUNO",
        "QT_TABLET_ALUNO",
        "IN_INTERNET",
        "IN_LABORATORIO_INFORMATICA",
    }

    all_cols = pd.read_csv(csv_path, sep=";", encoding="latin1", nrows=0, low_memory=False).columns
    usecols = [c for c in all_cols if c in base_cols]
    required_minimum = {"CO_MUNICIPIO", "IN_INTERNET", "IN_LABORATORIO_INFORMATICA"}
    if not required_minimum.issubset(set(usecols)):
        raise RuntimeError(
            f"CSV do Censo Escolar sem colunas mínimas: esperado {required_minimum}, obtido {set(usecols)}"
        )

    df = pd.read_csv(csv_path, sep=";", encoding="latin1", usecols=usecols, low_memory=False)

    numeric_cols = [
        "CO_MUNICIPIO",
        "CO_REGIAO",
        "TP_DEPENDENCIA",
        "QT_MAT_BAS",
        "QT_COMP_ALUNO",
        "QT_COMP_PORTATIL_ALUNO",
        "QT_TABLET_ALUNO",
        "IN_INTERNET",
        "IN_LABORATORIO_INFORMATICA",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    qt_comp_aluno = df["QT_COMP_ALUNO"] if "QT_COMP_ALUNO" in df.columns else 0
    qt_comp_portatil = df["QT_COMP_PORTATIL_ALUNO"] if "QT_COMP_PORTATIL_ALUNO" in df.columns else 0
    qt_tablet = df["QT_TABLET_ALUNO"] if "QT_TABLET_ALUNO" in df.columns else 0

    df["qt_comp_equiv"] = (
        pd.Series(qt_comp_aluno, index=df.index).fillna(0)
        + pd.Series(qt_comp_portatil, index=df.index).fillna(0)
        + pd.Series(qt_tablet, index=df.index).fillna(0)
    )
    df["qt_mat_bas"] = pd.to_numeric(df.get("QT_MAT_BAS", np.nan), errors="coerce")
    df["internet_bin"] = (df["IN_INTERNET"] == 1).astype(float)
    df["lab_info_bin"] = (df["IN_LABORATORIO_INFORMATICA"] == 1).astype(float)

    if "TP_DEPENDENCIA" in df.columns:
        df["escola_publica_bin"] = df["TP_DEPENDENCIA"].isin([1, 2, 3]).astype(float)
    else:
        df["escola_publica_bin"] = np.nan

    grouped = df.groupby("CO_MUNICIPIO", dropna=True).agg(
        co_regiao=("CO_REGIAO", "first") if "CO_REGIAO" in df.columns else ("CO_MUNICIPIO", "size"),
        no_regiao=("NO_REGIAO", "first") if "NO_REGIAO" in df.columns else ("CO_MUNICIPIO", "size"),
        n_escolas=("CO_MUNICIPIO", "size"),
        soma_comp_equiv=("qt_comp_equiv", "sum"),
        soma_matriculas=("qt_mat_bas", "sum"),
        pct_escolas_internet=("internet_bin", "mean"),
        pct_escolas_lab_informatica=("lab_info_bin", "mean"),
        pct_escolas_publicas=("escola_publica_bin", "mean"),
    ).reset_index()

    if "CO_REGIAO" not in df.columns:
        grouped["co_regiao"] = np.nan
    if "NO_REGIAO" not in df.columns:
        grouped["no_regiao"] = np.nan

    grouped["ano"] = int(year)
    grouped["pct_escolas_internet"] = grouped["pct_escolas_internet"] * 100
    grouped["pct_escolas_lab_informatica"] = grouped["pct_escolas_lab_informatica"] * 100
    grouped["pct_escolas_publicas"] = grouped["pct_escolas_publicas"] * 100
    grouped["comp_equiv_por_aluno"] = np.where(
        grouped["soma_matriculas"] > 0,
        grouped["soma_comp_equiv"] / grouped["soma_matriculas"],
        np.nan,
    )
    grouped["tipo_escola_dominante"] = np.where(
        grouped["pct_escolas_publicas"] >= 50,
        "Pública",
        "Privada",
    )
    grouped = grouped.rename(columns={"CO_MUNICIPIO": "co_municipio_ibge"})

    out_dir = INTERMEDIATE_BASE_DIR / "censo_escolar_hardware" / str(year)
    out_file = out_dir / f"censo_escolar_hardware_municipal_{year}.parquet"
    saved = save_dataframe_with_fallback(grouped, out_file)

    return {
        "censo_hardware_output": saved,
        "censo_hardware_rows": int(grouped.shape[0]),
        "censo_hardware_columns": int(grouped.shape[1]),
        "censo_hardware_source_csv": str(csv_path.relative_to(PROJECT_ROOT)),
    }


def consolidate_censo_hardware_panel() -> dict[str, Any] | None:
    """Consolida anos disponíveis em um único painel 2021-2023 (ou parcial)."""
    base_dir = INTERMEDIATE_BASE_DIR / "censo_escolar_hardware"
    if not base_dir.exists():
        return None

    frames: list[pd.DataFrame] = []
    sources: list[str] = []
    for year_dir in sorted(base_dir.glob("*")):
        if not year_dir.is_dir():
            continue

        parquet_candidates = list(year_dir.glob("censo_escolar_hardware_municipal_*.parquet"))
        csv_candidates = list(year_dir.glob("censo_escolar_hardware_municipal_*.csv"))

        source_file: Path | None = None
        if parquet_candidates:
            source_file = parquet_candidates[0]
            df = pd.read_parquet(source_file)
        elif csv_candidates:
            source_file = csv_candidates[0]
            df = pd.read_csv(source_file)
        else:
            continue

        frames.append(df)
        sources.append(str(source_file.relative_to(PROJECT_ROOT)))

    if not frames:
        return None

    panel = pd.concat(frames, ignore_index=True)
    panel_out = INTERMEDIATE_BASE_DIR / "censo_escolar_hardware_municipal_2021_2023.parquet"
    saved_panel = save_dataframe_with_fallback(panel, panel_out)

    return {
        "panel_output": saved_panel,
        "panel_sources": sources,
        "panel_rows": int(panel.shape[0]),
        "panel_columns": int(panel.shape[1]),
    }


def ingest_source(
    source: dict[str, Any],
    preview_rows: int,
    *,
    verify_ssl: bool,
    timeout: int,
) -> dict[str, Any]:
    """Executa ciclo completo para uma fonte INEP."""
    dataset = str(source["dataset"]).strip()
    year = str(source["year"]).strip()
    url = str(source["url"]).strip()

    sep = str(source.get("sep", ";"))
    encoding = str(source.get("encoding", "latin1"))

    fallback_name = f"{dataset}_{year}.zip"
    filename = source.get("filename") or sanitize_download_name(url, fallback_name)
    download_path = TMP_DIR / filename

    raw_target_dir = RAW_BASE_DIR / dataset / year
    raw_target_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n[INEP] dataset={dataset} year={year}")
    print(f" - URL: {url}")
    print(f" - Download: {download_path}")
    bytes_written = stream_download(
        url,
        download_path,
        verify_ssl=verify_ssl,
        timeout=timeout,
    )
    print(f" - Tamanho baixado: {bytes_written} bytes")

    if download_path.suffix.lower() == ".zip":
        extracted_tabular = extract_tabular_files(download_path, raw_target_dir)
    else:
        extracted_tabular = copy_if_tabular(download_path, raw_target_dir)

    pandas_check = {
        "status": "not_performed",
        "message": "Nenhum arquivo tabular identificado para preview.",
    }

    outputs: dict[str, Any] = {}
    if extracted_tabular:
        preview_file = select_preview_file(extracted_tabular, dataset=dataset)
        if preview_file is not None:
            print(f" - Preview pandas: {preview_file}")
            df_preview = read_preview_with_pandas(preview_file, sep=sep, encoding=encoding, nrows=preview_rows)
        else:
            df_preview = pd.DataFrame()

        outputs = write_preview_outputs(
            df_preview=df_preview,
            dataset=dataset,
            year=year,
            source_stem=Path(filename).stem,
        )
        pandas_check = {
            "status": "success",
            "rows_preview": int(df_preview.shape[0]),
            "cols_preview": int(df_preview.shape[1]),
        }

        if dataset == "censo_escolar":
            censo_csv = None
            for path in extracted_tabular:
                name = path.name.lower()
                if path.suffix.lower() == ".csv" and "microdados_ed_basica" in name:
                    censo_csv = path
                    break
            if censo_csv is not None:
                print(f" - Agregando hardware municipal: {censo_csv}")
                outputs.update(aggregate_censo_hardware(censo_csv, year=year))

    return {
        "dataset": dataset,
        "year": year,
        "url": url,
        "download_date": datetime.now().isoformat(),
        "status": "success",
        "downloaded_file": str(download_path.relative_to(PROJECT_ROOT)),
        "downloaded_size_bytes": bytes_written,
        "tabular_files_count": len(extracted_tabular),
        "tabular_files": [str(p.relative_to(PROJECT_ROOT)) for p in extracted_tabular],
        "pandas_check": pandas_check,
        **outputs,
    }


def parse_sources_from_file(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de fontes não encontrado: {path}")

    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and "sources" in payload and isinstance(payload["sources"], list):
        return payload["sources"]
    raise ValueError("Formato inválido: use uma lista JSON ou {'sources': [...]}.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingestão de dados administrativos do INEP")
    parser.add_argument("--sources-file", type=Path, help="Arquivo JSON com fontes INEP")
    parser.add_argument("--dataset", type=str, help="Nome do dataset (ex.: censo_escolar)")
    parser.add_argument("--year", type=str, help="Ano do dataset")
    parser.add_argument("--url", type=str, help="URL de download")
    parser.add_argument("--filename", type=str, help="Nome de arquivo local para o download")
    parser.add_argument("--sep", type=str, default=";", help="Separador CSV (default: ;)")
    parser.add_argument("--encoding", type=str, default="latin1", help="Encoding para CSV/TXT")
    parser.add_argument("--preview-rows", type=int, default=5000, help="Linhas de preview com pandas")
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Desabilita verificação SSL (usar apenas quando necessário).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=180,
        help="Timeout de download HTTP em segundos.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ensure_dirs()

    sources: list[dict[str, Any]] = []
    if args.sources_file:
        sources = parse_sources_from_file(args.sources_file)
    elif args.dataset and args.year and args.url:
        sources = [
            {
                "dataset": args.dataset,
                "year": args.year,
                "url": args.url,
                "filename": args.filename,
                "sep": args.sep,
                "encoding": args.encoding,
            }
        ]
    else:
        raise SystemExit(
            "Informe --sources-file OU use --dataset --year --url para uma fonte única."
        )

    manifest = load_manifest()

    for source in sources:
        key = f"{source['dataset']}_{source['year']}"
        try:
            manifest[key] = ingest_source(
                source,
                preview_rows=args.preview_rows,
                verify_ssl=not args.insecure,
                timeout=args.timeout,
            )
        except Exception as exc:  # noqa: BLE001
            manifest[key] = {
                "dataset": str(source.get("dataset", "")),
                "year": str(source.get("year", "")),
                "url": str(source.get("url", "")),
                "download_date": datetime.now().isoformat(),
                "status": "error",
                "verify_ssl": not args.insecure,
                "error": str(exc),
            }
            print(f"[ERRO] {key}: {exc}")

    panel_info = consolidate_censo_hardware_panel()
    if panel_info:
        manifest["censo_escolar_hardware_panel"] = {
            "dataset": "censo_escolar_hardware_panel",
            "download_date": datetime.now().isoformat(),
            "status": "success",
            **panel_info,
        }

    save_manifest(manifest)
    print(f"\nManifesto INEP atualizado em: {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
