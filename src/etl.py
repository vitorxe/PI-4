import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]

DATA_RAW = BASE_DIR/"data"/"raw"

def carregar_comex_ano(
        ano: int,
        filename: str| None = None,
        sep: str= ";",
        encoding: str = "latin1",
        **read_csv_kwargs,
) -> pd.DataFrame:
    if filename is None:
        filename = f"exportacoes_{ano}.csv"

    file_path = DATA_RAW / filename

    if not file_path.exists():
        raise FileNotFoundError(
            f"Arquivo não encontrado em {file_path}. "
            f"Verifique se o arquivo existe e o nome está correto."
        )
    
    df = pd.read_csv(file_path, sep=sep, encoding=encoding, **read_csv_kwargs)

    df.columns = (
        df.columns
        .str.strip()
        .str.lower()
        .str.replace(" ", "_")
        .str.replace(".", "_")
    )

    return df