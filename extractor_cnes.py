"""Fase 1 — Ingestão e extração base a partir do CNES/DATASUS.

Baixa, por UF, os grupos "PF" (Profissional) e "ST" (Estabelecimentos) da
base pública do CNES via a biblioteca `pysus` (que fala com a API oficial
do DATASUS / FTP público — dado aberto, sem autenticação e com reuso
explicitamente permitido), filtra os profissionais cujo CBO corresponde a
"Médico ginecologista e obstetra" e cruza com os dados do estabelecimento
onde atuam (nome fantasia e telefone, quando publicados pelo próprio
estabelecimento de saúde no cadastro público).

Nenhuma rotina deste arquivo acessa sites de terceiros. Tudo aqui é leitura
de um dataset governamental aberto.
"""

from __future__ import annotations

import json
import logging
from typing import Optional

import pandas as pd

import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("extractor_cnes")

# Possíveis nomes de coluna para cada campo-alvo. O leiaute exato de exportação
# do CNES varia um pouco entre competências e entre os conversores DBC->
# parquet; por isso resolvemos cada campo por uma lista de aliases conhecidos
# e, na ausência de um match exato, por um fallback de substring — em vez de
# assumir um único nome fixo que pode não bater com a competência baixada.
ALIASES_PF_NOME = ["NOME", "NOME_PROF", "NM_PROF", "NOMEPROF"]
ALIASES_PF_CBO = ["CBO", "CBO2002", "CD_CBO"]
ALIASES_PF_CNES_ESTAB = ["CNES", "CO_CNES"]
# Campos candidatos para o número de registro no conselho (CRM). O layout
# público do CNES nem sempre expõe esse dado separadamente do CNS/CPF do
# profissional — quando não encontrado, o campo é marcado como N/A (ver
# README, seção "Limitações conhecidas").
ALIASES_PF_REGISTRO = ["REGISTRO", "NU_REGISTRO", "NUREGISTRO", "CRM"]

ALIASES_ST_CNES = ["CNES", "CO_CNES"]
ALIASES_ST_NOME_FANTASIA = ["NOME_FANTASIA", "NOMEFANTASIA", "NOFANTASIA", "FANTASIA"]
ALIASES_ST_TELEFONE = ["TELEFONE", "NUM_TEL1", "NU_TELEFONE", "TELEFONE1", "TEL"]


def _resolver_coluna(colunas: list[str], aliases: list[str]) -> Optional[str]:
    """Resolve o nome real da coluna em `colunas` a partir de uma lista de aliases.

    Primeiro tenta um match exato (case-insensitive), depois um match por
    substring, para tolerar variações de leiaute entre exportações do CNES.
    """
    colunas_upper = {c.upper(): c for c in colunas}

    for alias in aliases:
        if alias.upper() in colunas_upper:
            return colunas_upper[alias.upper()]

    for alias in aliases:
        for col_upper, col_original in colunas_upper.items():
            if alias.upper() in col_upper:
                return col_original

    return None


def _carregar_progresso() -> set[str]:
    """Lê o checkpoint JSONL e retorna o conjunto de UFs já processadas com sucesso."""
    if not config.CHECKPOINT_JSONL.exists():
        return set()

    processadas: set[str] = set()
    with open(config.CHECKPOINT_JSONL, "r", encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if not linha:
                continue
            registro = json.loads(linha)
            if registro.get("status") == "ok":
                processadas.add(registro["uf"])
    return processadas


def _registrar_progresso(uf: str, status: str, detalhe: str = "") -> None:
    """Acrescenta uma linha de checkpoint (append-only) para a UF processada."""
    with open(config.CHECKPOINT_JSONL, "a", encoding="utf-8") as f:
        f.write(json.dumps({"uf": uf, "status": status, "detalhe": detalhe}) + "\n")


def _baixar_grupo(uf: str, grupo: str) -> pd.DataFrame:
    """Baixa um grupo (PF ou ST) do CNES para uma UF/competência, como DataFrame."""
    from pysus.api._impl.databases import cnes as pysus_cnes

    return pysus_cnes(
        state=uf,
        year=config.ANO_COMPETENCIA,
        month=config.MES_COMPETENCIA,
        group=grupo,
        as_dataframe=True,
        show_progress=False,
    )


def _extrair_uf(uf: str) -> pd.DataFrame:
    """Extrai e cruza PF+ST do CNES para uma única UF, filtrando pelo CBO alvo."""
    df_pf = _baixar_grupo(uf, config.GRUPO_PROFISSIONAIS)
    if df_pf.empty:
        logger.warning("UF %s: nenhum registro retornado para o grupo PF.", uf)
        return pd.DataFrame(columns=config.COLUNAS_BASE)

    col_cbo = _resolver_coluna(list(df_pf.columns), ALIASES_PF_CBO)
    col_nome = _resolver_coluna(list(df_pf.columns), ALIASES_PF_NOME)
    col_cnes_estab = _resolver_coluna(list(df_pf.columns), ALIASES_PF_CNES_ESTAB)
    col_registro = _resolver_coluna(list(df_pf.columns), ALIASES_PF_REGISTRO)

    if col_cbo is None or col_nome is None or col_cnes_estab is None:
        raise RuntimeError(
            f"UF {uf}: não foi possível localizar as colunas essenciais "
            f"(CBO/nome/CNES do estabelecimento) no grupo PF. "
            f"Colunas disponíveis: {list(df_pf.columns)}"
        )

    codigos_cbo_alvo = set(config.CBO_ALVO.keys())
    df_filtrado = df_pf[df_pf[col_cbo].astype(str).str.strip().isin(codigos_cbo_alvo)].copy()

    if df_filtrado.empty:
        logger.info("UF %s: nenhum profissional com CBO alvo encontrado.", uf)
        return pd.DataFrame(columns=config.COLUNAS_BASE)

    df_filtrado["nome"] = df_filtrado[col_nome].astype(str).str.strip()
    df_filtrado["crm"] = (
        df_filtrado[col_registro].astype(str).str.strip()
        if col_registro is not None
        else config.VALOR_AUSENTE
    )
    df_filtrado["uf"] = uf
    df_filtrado["cnes_estab"] = df_filtrado[col_cnes_estab].astype(str).str.strip()

    # Cruza com o grupo ST para obter nome fantasia e telefone do estabelecimento.
    df_st = _baixar_grupo(uf, config.GRUPO_ESTABELECIMENTOS)
    if not df_st.empty:
        col_st_cnes = _resolver_coluna(list(df_st.columns), ALIASES_ST_CNES)
        col_st_nome = _resolver_coluna(list(df_st.columns), ALIASES_ST_NOME_FANTASIA)
        col_st_tel = _resolver_coluna(list(df_st.columns), ALIASES_ST_TELEFONE)

        if col_st_cnes is not None:
            df_st = df_st.copy()
            df_st["_cnes_join"] = df_st[col_st_cnes].astype(str).str.strip()
            df_st_reduzido = pd.DataFrame({"_cnes_join": df_st["_cnes_join"]})
            df_st_reduzido["estabelecimento"] = (
                df_st[col_st_nome].astype(str).str.strip()
                if col_st_nome is not None
                else config.VALOR_AUSENTE
            )
            df_st_reduzido["telefone_estab"] = (
                df_st[col_st_tel].astype(str).str.strip()
                if col_st_tel is not None
                else config.VALOR_AUSENTE
            )
            df_st_reduzido = df_st_reduzido.drop_duplicates(subset="_cnes_join")

            df_filtrado = df_filtrado.merge(
                df_st_reduzido,
                left_on="cnes_estab",
                right_on="_cnes_join",
                how="left",
            )
        else:
            df_filtrado["estabelecimento"] = config.VALOR_AUSENTE
            df_filtrado["telefone_estab"] = config.VALOR_AUSENTE
    else:
        df_filtrado["estabelecimento"] = config.VALOR_AUSENTE
        df_filtrado["telefone_estab"] = config.VALOR_AUSENTE

    df_filtrado["estabelecimento"] = df_filtrado["estabelecimento"].fillna(config.VALOR_AUSENTE)
    df_filtrado["telefone_estab"] = df_filtrado["telefone_estab"].fillna(config.VALOR_AUSENTE)

    return df_filtrado[config.COLUNAS_BASE].reset_index(drop=True)


def extrair_base_cnes(ufs: Optional[list[str]] = None, retomar: bool = True) -> pd.DataFrame:
    """Executa a extração do CNES para todas as UFs (ou uma lista específica).

    Retoma automaticamente de onde parou (via checkpoint JSONL) se `retomar`
    for True e já existir progresso salvo — útil para reexecuções após
    interrupção de rede em uma extração nacional.
    """
    ufs_alvo = ufs if ufs is not None else config.UFS_BRASIL
    ufs_ja_processadas = _carregar_progresso() if retomar else set()

    resultados: list[pd.DataFrame] = []

    # Se já existir um CSV parcial de execuções anteriores, carrega para
    # não perder o que já foi extraído.
    if retomar and config.BASE_MEDICOS_CNES_CSV.exists() and ufs_ja_processadas:
        resultados.append(pd.read_csv(config.BASE_MEDICOS_CNES_CSV, dtype=str))

    for uf in ufs_alvo:
        if uf in ufs_ja_processadas:
            logger.info("UF %s já processada anteriormente — pulando.", uf)
            continue

        logger.info("Extraindo CNES para UF %s (competência %02d/%d)...",
                    uf, config.MES_COMPETENCIA, config.ANO_COMPETENCIA)
        try:
            df_uf = _extrair_uf(uf)
            resultados.append(df_uf)
            _registrar_progresso(uf, "ok", detalhe=f"{len(df_uf)} registros")
            logger.info("UF %s: %d profissionais encontrados.", uf, len(df_uf))
        except Exception as exc:  # noqa: BLE001 — pipeline deve seguir para as demais UFs
            logger.error("Falha ao extrair UF %s: %s", uf, exc)
            _registrar_progresso(uf, "erro", detalhe=str(exc))
            continue

        # Persiste progresso parcial a cada UF, para que uma interrupção não
        # exija reprocessar tudo desde o início.
        pd.concat(resultados, ignore_index=True).to_csv(config.BASE_MEDICOS_CNES_CSV, index=False)

    if not resultados:
        return pd.DataFrame(columns=config.COLUNAS_BASE)

    return pd.concat(resultados, ignore_index=True)


if __name__ == "__main__":
    base = extrair_base_cnes()
    logger.info("Extração concluída: %d registros salvos em %s", len(base), config.BASE_MEDICOS_CNES_CSV)
