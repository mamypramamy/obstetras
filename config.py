"""Configuração central do pipeline de obstetras/ginecologistas do CNES.

Este pipeline usa exclusivamente a base pública CNES (Cadastro Nacional de
Estabelecimentos de Saúde), disponibilizada pelo DATASUS para reuso
irrestrito. Não há aqui nenhuma rotina de coleta de dados pessoais em sites
de terceiros (Doctoralia, Google Business etc.) — ver README.md para o
motivo dessa decisão de escopo.
"""

from pathlib import Path

# Código CBO (Classificação Brasileira de Ocupações) para a especialidade.
# 225250 = "Médico ginecologista e obstetra" — no CBO brasileiro não existe
# um código separado só para "obstetra": a especialidade médica reconhecida
# pelo CFM/CNES é "Ginecologia e Obstetrícia", registrada sob este único
# código. Confirmado em 2026-07-23 via busca à base pública de ocupações
# (ocupacoes.com.br/cbo-mte/225250, codigocbo.com.br/cbo-225250).
CBO_ALVO = {
    "225250": "Médico ginecologista e obstetra",
}

# Todas as 27 UFs — o CNES é consultado estado a estado.
UFS_BRASIL = [
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO",
    "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
    "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
]

# Grupos de arquivo dentro da base CNES (ver pysus.api.ftp.databases.CNES):
#   PF = Profissional (vínculo profissional x estabelecimento, contém CBO)
#   ST = Estabelecimentos (nome fantasia, telefone, endereço do estab.)
GRUPO_PROFISSIONAIS = "PF"
GRUPO_ESTABELECIMENTOS = "ST"

# Competência (ano/mês) da base CNES a consultar. O CNES publica a base com
# defasagem de 1-2 meses; ajuste conforme a competência mais recente
# disponível em https://cnes.datasus.gov.br/pages/downloads/arquivosBaseDados.jsp
ANO_COMPETENCIA = 2026
MES_COMPETENCIA = 5

# Diretórios de trabalho
BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
CHECKPOINT_DIR = BASE_DIR / "checkpoints"

OUTPUT_DIR.mkdir(exist_ok=True)
CHECKPOINT_DIR.mkdir(exist_ok=True)

# Arquivo intermediário da Fase 1 (extração bruta do CNES)
BASE_MEDICOS_CNES_CSV = OUTPUT_DIR / "base_medicos_cnes.csv"

# Arquivos finais da Fase 3 (após limpeza/validação/dedup)
OUTPUT_CSV_FINAL = OUTPUT_DIR / "obstetras_brasil_enriquecido.csv"
OUTPUT_JSON_FINAL = OUTPUT_DIR / "obstetras_brasil_enriquecido.json"

# Checkpoint (JSON Lines) para retomar extração por UF caso o processo seja
# interrompido — cada linha registra a UF já processada com sucesso.
CHECKPOINT_JSONL = CHECKPOINT_DIR / "extracao_progress.jsonl"

# Colunas do dataframe final da Fase 1, na ordem exigida
COLUNAS_BASE = [
    "nome",
    "crm",
    "uf",
    "estabelecimento",
    "cnes_estab",
    "telefone_estab",
]

VALOR_AUSENTE = "N/A"
