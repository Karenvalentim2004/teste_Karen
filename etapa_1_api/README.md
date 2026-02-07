# Teste - Extração de Dados ANS

Este projeto realiza a extração automatizada das Demonstrações Contábeis do site de Dados Abertos.

## Descrição da Solução
O script foi desenvolvido em Python e utiliza a técnica de *Web Scraping* para navegar pela estrutura de diretórios da ANS. A lógica consiste em:
1. Listar as pastas de anos disponíveis.
2. Acessar as pastas dos anos mais recentes.
3. Identificar e baixar os arquivos dos últimos 3 trimestres que possuem dados disponíveis (formatos `.csv` ou `.zip`).
4. Armazenar os arquivos localmente na pasta `demonstracoes_contabeis`.

## Requisitos
* Python 3.8 ou superior
* Bibliotecas: `requests` e `beautifulsoup4`

## Como Instalar e Rodar

1. Clone ou baixe este repositório.
2. Abra o terminal na pasta do projeto e instale as dependências:
   ```bash
   pip install requests beautifulsoup4