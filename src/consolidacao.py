import pandas as pd

def consolidar_anos(lista_de_dfs):
    df_all = pd.concat(lista_de_dfs, ignore_index = True)
    return df_all