import pandas as pd
from pathlib import Path


def transformar_dados(df_raw):
    colunas_uteis = [
        'co_ano', 'co_mes', 'sh4', 'co_pais', 'sg_uf_mun', 'co_mun', 'kg_liquido', 'vl_fob'
    ]
    
    df = df_raw[colunas_uteis].copy()

    df['data'] = pd.to_datetime({
        'year': df['co_ano'],
        'month': df['co_mes'],
        'day': 1
    })

    df = df[df['vl_fob'] > 0]
    df = df[df['kg_liquido'] > 0]

    return df