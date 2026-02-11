# Etapa 1 - Acesso à API
# Itens contemplados: 1.1, 1.2, 1.3

import os
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import zipfile
import pandas as pd
from datetime import datetime
import logging
import re
import sys


# Configurações de URL e Pastas
BASE_URL = "https://dadosabertos.ans.gov.br/FTP/PDA/informacoes_consolidadas_de_beneficiarios-024/"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PASTA_DOWNLOAD = os.path.join(SCRIPT_DIR, "demonstracoes_contabeis")
PASTA_EXTRAIDOS = os.path.join(PASTA_DOWNLOAD, "extraidos")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"}

os.makedirs(PASTA_DOWNLOAD, exist_ok=True)
os.makedirs(PASTA_EXTRAIDOS, exist_ok=True)

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format='%(levelname)s:%(name)s:%(message)s')

# ACESSO E MAPEAMENTO DE TRIMESTRES

def obter_trimestres_do_ano(ano):
    
    try:
        url_ano = urljoin(BASE_URL, f"{ano}/")
        response = requests.get(url_ano, headers=HEADERS, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')

        trimestres = set()
        for link in soup.find_all('a', href=True):
            href = link.get('href').strip()
            
            # Procura por padrões de trimestres nos nomes dos arquivos
            match = re.search(rf'([1-5])[Tt_-]?{ano}', href)
            if match:
                numero_tri = match.group(1)
                trimestres.add(f"{numero_tri}T{ano}")

        return sorted(list(trimestres), reverse=True)
    except Exception as e:
        logging.error(f"Erro ao acessar trimestres do ano {ano}: {e}")
        return []

def obter_trimestres_disponiveis():
    try:
        response = requests.get(BASE_URL, headers=HEADERS, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')

        lista_anos_tri = []
        for link in soup.find_all('a'):
            text = link.get_text().strip().replace('/', '')
            if re.match(r'^\d{4}$', text):
                ano = text
                logging.info(f"Verificando ano: {ano}")
                trimestres_ano = obter_trimestres_do_ano(ano)
                for tri in trimestres_ano:
                    lista_anos_tri.append((ano, tri))

        lista_anos_tri.sort(key=lambda x: x[1], reverse=True)
        return lista_anos_tri[:3] 
    except Exception as e:
        logging.error(f"Erro ao acessar a API: {e}")
        return []

#2. DOWNLOAD E EXTRAÇÃO

def baixar_arquivos_trimestres(ano, trimestre_padrao):
    # Busca na raiz do ano
    url_ano = urljoin(BASE_URL, f"{ano}/")
    numero_tri = trimestre_padrao[0]
    arquivos_baixados = []

    try:
        response = requests.get(url_ano, headers=HEADERS, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')

        for link in soup.find_all('a', href=True):
            href = link['href']
            # Procura por arquivos que correspondem ao trimestre desejado
            if href.endswith('.zip') and numero_tri in href and ano in href:
                url_arquivo = urljoin(url_ano, href)
                nome_local = f"{ano}_{trimestre_padrao}_{href}"
                caminho_local = os.path.join(PASTA_DOWNLOAD, nome_local)

                logging.info(f"Baixando: {href}")
                resp_arquivo = requests.get(url_arquivo, headers=HEADERS, timeout=60)
                with open(caminho_local, 'wb') as f:
                    f.write(resp_arquivo.content)
                
                arquivos_baixados.append((caminho_local, ano, trimestre_padrao))
        return arquivos_baixados
    except Exception as e:
        logging.error(f"Erro ao baixar de {ano}: {e}")
        return arquivos_baixados

def extrair_zip(caminho_zip, pasta_destino):
    try:
        with zipfile.ZipFile(caminho_zip, 'r') as zip_ref:
            zip_ref.extractall(pasta_destino)
        return True
    except Exception as e:
        logging.error(f"Erro ao extrair {caminho_zip}: {e}")
        return False

# IDENTIFICAÇÃO E CONSOLIDAÇÃO

def identificar_arquivo_despesas(caminho_arquivo):
    nome_arquivo = os.path.basename(caminho_arquivo).lower()
    palavras_chave = ['despesa', 'evento', 'sinistro', 'contabil', 'demonstracao']
    
    if any(p in nome_arquivo for p in palavras_chave):
        return True

    # Verificação interna por colunas
    if caminho_arquivo.endswith(('.csv', '.txt')):
        try:
            df_temp = pd.read_csv(caminho_arquivo, nrows=1, sep=';', engine='python', encoding='latin-1')
            cols = [str(c).lower() for c in df_temp.columns]
            if any(p in ' '.join(cols) for p in ['cnpj', 'valor', 'vl_']):
                return True
        except: pass
    return False

def normalizar_dados(caminho_arquivo):
    try:
        if caminho_arquivo.lower().endswith('.xlsx'):
            df = pd.read_excel(caminho_arquivo, dtype=str)
        else:
            df = pd.read_csv(caminho_arquivo, sep=None, engine='python', encoding='latin-1', on_bad_lines='skip', dtype=str)
        # normaliza nomes de colunas
        df.columns = [str(col).lower().strip().strip('\ufeff') for col in df.columns]
        return df
    except Exception as e:
        logging.error(f"Erro ao ler {caminho_arquivo}: {e}")
        return None

def consolidar_dados(arquivos_despesas):
    dados_list = []
    inconsistencias = {'cnpj_duplicado': [], 'formato_inconsistente': []}

#     mapeamento = {
#         'registro_ans': ['registro_ans', 'reg_ans', 'reg_ans'],
#         'cnpj': ['cnpj', 'cnpj_operadora'],
#         'razao_social': ['razao_social', 'nome_operadora', 'descricao'],
#         'despesa': ['vl_eventos', 'vl_sinistros', 'vl_movimentacao', 'vl_saldo_final', 'vl_saldo_inicial']
#     }

#     for caminho, ano, tri in arquivos_despesas:
#         df = normalizar_dados(caminho)
#         if df is None:
#             inconsistencias['formato_inconsistente'].append(caminho)
#             continue

#         cols = set(df.columns)
#         col_map = {}
#         for padrao, aliases in mapeamento.items():
#             for a in aliases:
#                 if a in cols:
#                     col_map[padrao] = a
#                     break

#         # valida colunas mínimas
#         if 'registro_ans' not in col_map or 'despesa' not in col_map:
#             logging.warning(f"Pular arquivo (colunas obrigatórias ausentes): {caminho} -> {list(df.columns)}")
#             inconsistencias['formato_inconsistente'].append(caminho)
#             continue

#         out = pd.DataFrame()
#         out['registro_ans'] = df[col_map['registro_ans']].astype(str).str.strip()
#         out['cnpj'] = df[col_map['cnpj']] if 'cnpj' in col_map else None
#         if 'razao_social' in col_map:
#             out['razao_social'] = df[col_map['razao_social']]
#         else:
#             out['razao_social'] = df[col_map['registro_ans']]  # fallback se não houver nome

#         out['despesa'] = df[col_map['despesa']].astype(str)

#         # limpeza numérica: remove caracteres não numéricos, converte vírgula->ponto
#         out['despesa'] = out['despesa'].str.replace(r'[^\d\-,.]', '', regex=True).str.replace('.', '', regex=False).str.replace(',', '.', regex=False)
#         out['despesa'] = pd.to_numeric(out['despesa'], errors='coerce').fillna(0)

#         out['ano'] = ano
#         out['trimestre'] = tri
#         out['suspeito'] = out['despesa'] <= 0

#         dados_list.append(out)
#         logging.info(f"Consolidado: {os.path.basename(caminho)}")

#     if not dados_list:
#         return None, inconsistencias

#     df_final = pd.concat(dados_list, ignore_index=True)

#     mapping = {}
#     reg_aliases = ['registro_ans', 'reg_ans', 'reg_ans']
#     cnpj_aliases = ['cnpj', 'cnpj_operadora']

    for root, _, files in os.walk(PASTA_EXTRAIDOS):
        for fname in files:
            if not fname.lower().endswith(('.csv', '.txt', '.xlsx')):
                continue
            caminho = os.path.join(root, fname)
    #         try:
    #             df_temp = normalizar_dados(caminho)
    #             if df_temp is None:
    #                 continue
    #             cols = set(df_temp.columns)
    #             reg_col = next((c for c in cols if c in reg_aliases), None)
    #             cnpj_col = next((c for c in cols if c in cnpj_aliases), None)
    #             if reg_col and cnpj_col:
    #                 # coletar mapeamento
    #                 for r, c in zip(df_temp[reg_col].astype(str), df_temp[cnpj_col].astype(str)):
    #                     r = r.strip()
    #                     c = re.sub(r"\D", "", str(c)).zfill(14)
    #                     if r and c and c != '0'*14:
    #                         if r not in mapping:
    #                             mapping[r] = c
    #         except Exception:
    #             continue

    # logging.info(f"Mapeamento local encontrado (pares registro->cnpj): {len(mapping)}")

    #limpar coluna cnpj
    # def _clean_cnpj(v):
    #     if pd.isna(v):
    #         return ''
    #     s = str(v)
    #     s = re.sub(r"\D", "", s)
    #     return s

    # df_final['cnpj'] = df_final['cnpj'].apply(_clean_cnpj)

    # preencher a partir do mapeamento local
    # if mapping:
    #     mask_empty = df_final['cnpj'] == ''
    #     df_final.loc[mask_empty, 'cnpj'] = df_final.loc[mask_empty, 'registro_ans'].map(mapping).fillna('')

    # #usar registro_ans quando ainda não houver cnpj
    # mask_empty = df_final['cnpj'] == ''
    # df_final.loc[mask_empty, 'cnpj'] = df_final.loc[mask_empty, 'registro_ans'].astype(str)

    # # padronizar para 14 dígitos 
    # df_final['cnpj'] = df_final['cnpj'].astype(str).str.replace(r"\D", "", regex=True).str.zfill(14)

    # return df_final, inconsistencias

#SALVAMENTO E EXECUÇÃO 

def salvar_consolidado(df, caminho_saida, inconsistencias):
    try:
        df.to_csv(caminho_saida, index=False, encoding='utf-8-sig')
        relatorio_path = caminho_saida.replace('.csv', '_relatorio.txt')
        with open(relatorio_path, 'w', encoding='utf-8') as f:
            f.write(f"Relatório de Inconsistências - {datetime.now()}\n")
            for k, v in inconsistencias.items():
                f.write(f"\n{k.upper()}:\n" + "\n".join([str(i) for i in v]) if v else f"\n{k.upper()}: Nenhum\n")
        
        zip_path = caminho_saida.replace('.csv', '.zip')
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as z:
            z.write(caminho_saida, os.path.basename(caminho_saida))
            z.write(relatorio_path, os.path.basename(relatorio_path))
        return zip_path
    except Exception as e:
        logging.error(f"Erro ao salvar: {e}")
        return None

def main():
    logging.info("Iniciando processamento ANS...")
    trimestres = obter_trimestres_disponiveis()
    
    if not trimestres:
        logging.error("Nenhum dado encontrado no servidor.")
        return

    arquivos_identificados = []
    for ano, tri in trimestres:
        logging.info(f"Processando {tri}...")
        zips = baixar_arquivos_trimestres(ano, tri)
        
        for caminho_zip, ano_ref, tri_ref in zips:
            pasta_dest = os.path.join(PASTA_EXTRAIDOS, f"{ano_ref}_{tri_ref}")
            if extrair_zip(caminho_zip, pasta_dest):
                for raiz, _, arquivos in os.walk(pasta_dest):
                    for arq in arquivos:
                        caminho_full = os.path.join(raiz, arq)
                        if identificar_arquivo_despesas(caminho_full):
                            arquivos_identificados.append((caminho_full, ano_ref, tri_ref))

    df_final, inc = consolidar_dados(arquivos_identificados)
    
    if df_final is not None:
        
        caminho_csv = os.path.join(PASTA_DOWNLOAD, "consolidado_despesas.csv")
        df_export = pd.DataFrame()
        df_export['CNPJ'] = df_final['cnpj']
        df_export['RazaoSocial'] = df_final['razao_social']
        df_export['Trimestre'] = df_final['trimestre']
        df_export['Ano'] = df_final['ano']
        df_export['ValorDespesas'] = df_final['despesa']

        zip_res = salvar_consolidado(df_export, caminho_csv, inc)
        logging.info(f"Sucesso! Arquivo final: {zip_res}")
    else:
        logging.error("A consolidação falhou. Verifique os nomes das colunas nos arquivos baixados.")

    #baixar/extrair zips 
    logging.info(f"arquivos_identificados (len={len(arquivos_identificados)}): {arquivos_identificados[:20]}")

    logging.info("Listando arquivos extraídos em PASTA_EXTRAIDOS:")
    for root, _, files in os.walk(PASTA_EXTRAIDOS):
        for f in files:
            if f.lower().endswith(('.csv', '.txt', '.xlsx')):
                caminho = os.path.join(root, f)
                logging.info(f" - {caminho}")
                try:
                    if caminho.lower().endswith('.xlsx'):
                        df_tmp = pd.read_excel(caminho, nrows=1)
                    else:
                        df_tmp = pd.read_csv(caminho, sep=None, engine='python', nrows=1, encoding='latin-1', on_bad_lines='skip')
                    logging.info(f"   colunas: {list(df_tmp.columns)}")
                except Exception as e:
                    logging.error(f"   erro ao ler {os.path.basename(caminho)}: {e}")

if __name__ == "__main__":
    main()