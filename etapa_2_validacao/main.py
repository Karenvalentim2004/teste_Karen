# Etapa 2 - Validação de Dados
# Itens contemplados: 2.1, 2.2, 2.3

import os
import requests
import pandas as pd
import logging
import re
import zipfile
from io import BytesIO

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PASTA_DOWNLOAD = os.path.join(SCRIPT_DIR, "operadoras_de_plano")
PASTA_ETAPA1 = os.path.join(os.path.dirname(SCRIPT_DIR), "etapa_1_api", "demonstracoes_contabeis")

os.makedirs(PASTA_DOWNLOAD, exist_ok=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

def validar_cnpj(cnpj):
    cnpj = re.sub(r"\D", "", str(cnpj)).zfill(14)
    if len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False

    def calc(c, p):
        s = sum(int(n) * w for n, w in zip(c, p))
        r = s % 11
        return "0" if r < 2 else str(11 - r)

    p1 = [5,4,3,2,9,8,7,6,5,4,3,2]
    p2 = [6] + p1
    return cnpj[-2:] == calc(cnpj[:12], p1) + calc(cnpj[:13], p2)

# 1. LEITURA DO CONSOLIDADO
caminho_csv = os.path.join(PASTA_ETAPA1, "consolidado_despesas.csv")
if not os.path.exists(caminho_csv):
    raise FileNotFoundError(f"Arquivo não encontrado em: {caminho_csv}")

df = pd.read_csv(caminho_csv)
logging.info(f"Dados carregados: {len(df)} registros.")

#Mapear colunas vindas da Etapa 1
cols_lower = {c.lower(): c for c in df.columns}

if 'cnpj' not in df.columns:
    if 'cnpj' in cols_lower:
        df['cnpj'] = df[cols_lower['cnpj']]

if 'razao_social' not in df.columns:
    if 'razaosocial' in cols_lower:
        df['razao_social'] = df[cols_lower['razaosocial']]
    elif 'razao_social' in cols_lower:
        df['razao_social'] = df[cols_lower['razao_social']]

if 'despesa' not in df.columns:
    if 'valordespesas' in cols_lower:
        df['despesa'] = df[cols_lower['valordespesas']]
    elif 'valor_despesas' in cols_lower:
        df['despesa'] = df[cols_lower['valor_despesas']]

if 'trimestre' not in df.columns and 'trimestre' in cols_lower:
    df['trimestre'] = df[cols_lower['trimestre']]
if 'ano' not in df.columns and 'ano' in cols_lower:
    df['ano'] = df[cols_lower['ano']]

logging.info(f"Colunas após mapeamento: {list(df.columns)}")

# 2.1 VALIDAÇÕES
df['cnpj_limpo'] = df['cnpj'].apply(lambda x: re.sub(r"\D", "", str(x)).zfill(14))
df["cnpj_valido"] = df["cnpj_limpo"].apply(validar_cnpj)
logging.info(f"CNPJs válidos: {df['cnpj_valido'].sum()} | inválidos: {(~df['cnpj_valido']).sum()}")
df = df[df["razao_social"].notna() & (df["razao_social"].str.strip() != "")]
df["despesa"] = pd.to_numeric(df["despesa"], errors='coerce').fillna(0)
df = df[df["despesa"] > 0]

# 2.2 DOWNLOAD ANS
url_ans = "https://dadosabertos.ans.gov.br/FTP/PDA/operadoras_de_plano_de_saude_ativas/Relatorio_cadop.csv"
headers = {"User-Agent": "Mozilla/5.0"}

logging.info("Baixando dados da ANS...")
try:
    response = requests.get(url_ans, headers=headers, timeout=60)
    response.raise_for_status()

    ans = pd.read_csv(BytesIO(response.content), sep=";", encoding="latin-1", dtype=str)

    # Padronização de colunas
    mapeamento = {
        'Registro_ANS': 'RegistroANS',
        'Razão_Social': 'RazaoSocial_ANS',
        'CNPJ': 'CNPJ_ANS'
    }
    ans = ans.rename(columns=mapeamento)

    col_cnpj_ans = 'CNPJ_ANS' if 'CNPJ_ANS' in ans.columns else 'CNPJ'
    ans[col_cnpj_ans] = ans[col_cnpj_ans].str.replace(r"\D", "", regex=True).str.zfill(14)

    # Remove duplicidades de CNPJ
    ans = ans.drop_duplicates(subset=[col_cnpj_ans], keep="first")

    # Colunas desejadas
    colunas_disponiveis = [
        c for c in ["RegistroANS", "Modalidade", "UF"]
        if c in ans.columns
    ]

    # Join (LEFT JOIN)
    df_final = df.merge(
        ans[[col_cnpj_ans] + colunas_disponiveis],
        left_on="cnpj_limpo",
        right_on=col_cnpj_ans,
        how="left"
    )

    # Tratamento de CNPJs sem correspondência
    for col in ["RegistroANS", "Modalidade", "UF"]:
        if col in df_final.columns:
            df_final[col] = df_final[col].fillna("Não Localizado")

    logging.info("Join concluído com sucesso.")

except Exception as e:
    logging.error(f"Erro ao processar dados: {e}")
    df_final = df.copy()
    for col in ["RegistroANS", "Modalidade", "UF"]:
        df_final[col] = "Erro no processamento"

# 2.3 AGREGAÇÃO
coluna_uf = "UF" if "UF" in df_final.columns else "uf"
if coluna_uf not in df_final.columns:
    df_final[coluna_uf] = "NI"

agrupado = df_final.groupby(["razao_social", coluna_uf], dropna=False).agg({
    'despesa': ['sum', 'mean', 'std']
}).reset_index()

agrupado.columns = ["RazaoSocial", "UF", "TotalDespesas", "MediaTrimestral", "DesvioPadrao"]
agrupado["DesvioPadrao"] = agrupado["DesvioPadrao"].fillna(0)
agrupado = agrupado.sort_values("TotalDespesas", ascending=False).reset_index(drop=True)

# Salvar resultados
caminho_final = os.path.join(PASTA_DOWNLOAD, "despesas_agregadas.csv")
agrupado.to_csv(caminho_final, index=False, encoding='utf-8-sig')

logging.info(f"Sucesso! Arquivo gerado em: {caminho_final}")
logging.info(f"Total de operadoras/UF registradas: {len(agrupado)}")

# 2.4 COMPACTAÇÃO
caminho_zip = os.path.join(PASTA_DOWNLOAD, "Teste_Karen.zip")

try:
    with zipfile.ZipFile(caminho_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.write(caminho_final, arcname="despesas_agregadas.csv")
        logging.info(f"Arquivo compactado com sucesso: {caminho_zip}")
except Exception as e:
    logging.error(f"Erro ao compactar arquivo: {e}")
