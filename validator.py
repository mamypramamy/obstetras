"""Fase 3 — Limpeza, normalização, validação e deduplicação.

Recebe o dataframe bruto extraído do CNES (extractor_cnes.py) e produz o
dataset final: telefones em E.164, textos normalizados, e-mails validados
(quando existentes) e um registro único por médico (chave composta
crm+uf). Nenhuma dependência de rede — é uma etapa puramente de dados.
"""

from __future__ import annotations

import re
import unicodedata

import pandas as pd

import config

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")

# DDDs válidos no Brasil (11 a 99, com alguns números reservados não usados).
DDD_VALIDOS = {
    "11", "12", "13", "14", "15", "16", "17", "18", "19",
    "21", "22", "24", "27", "28",
    "31", "32", "33", "34", "35", "37", "38",
    "41", "42", "43", "44", "45", "46",
    "47", "48", "49",
    "51", "53", "54", "55",
    "61", "62", "63", "64", "65", "66", "67", "68", "69",
    "71", "73", "74", "75", "77", "79",
    "81", "82", "83", "84", "85", "86", "87", "88", "89",
    "91", "92", "93", "94", "95", "96", "97", "98", "99",
}


def limpar_texto(valor: str) -> str:
    """Remove espaços redundantes e normaliza capitalização (Title Case)."""
    if valor is None or not isinstance(valor, str):
        return config.VALOR_AUSENTE

    valor = valor.strip()
    if valor == "" or valor.upper() in {"NAN", "NONE", "NULL"}:
        return config.VALOR_AUSENTE

    valor = re.sub(r"\s+", " ", valor)
    return valor.title()


def normalizar_telefone_e164(valor: str) -> str:
    """Converte um telefone brasileiro (com ou sem formatação) para E.164 (+55DDXXXXXXXXX).

    Retorna VALOR_AUSENTE se não for possível extrair um DDD válido + número
    com 8 ou 9 dígitos (padrão de telefone fixo/celular no Brasil).
    """
    if valor is None or not isinstance(valor, str):
        return config.VALOR_AUSENTE

    apenas_digitos = re.sub(r"\D", "", valor)

    # Remove código do país já presente (55) para reprocessar de forma uniforme.
    if apenas_digitos.startswith("55") and len(apenas_digitos) > 11:
        apenas_digitos = apenas_digitos[2:]

    if len(apenas_digitos) not in (10, 11):
        return config.VALOR_AUSENTE

    ddd = apenas_digitos[:2]
    numero = apenas_digitos[2:]

    if ddd not in DDD_VALIDOS:
        return config.VALOR_AUSENTE

    if len(numero) not in (8, 9):
        return config.VALOR_AUSENTE

    return f"+55{ddd}{numero}"


def validar_email(valor: str) -> str:
    """Retorna o e-mail normalizado (minúsculo) se sintaticamente válido, senão VALOR_AUSENTE."""
    if valor is None or not isinstance(valor, str):
        return config.VALOR_AUSENTE

    valor = valor.strip().lower()
    if EMAIL_REGEX.match(valor):
        return valor

    return config.VALOR_AUSENTE


def _remover_acentos(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )


def normalizar_uf(valor: str) -> str:
    if valor is None or not isinstance(valor, str):
        return config.VALOR_AUSENTE
    valor = valor.strip().upper()
    return valor if len(valor) == 2 else config.VALOR_AUSENTE


def normalizar_crm(valor: str) -> str:
    """Mantém apenas dígitos do número de registro; VALOR_AUSENTE se vazio."""
    if valor is None or not isinstance(valor, str) or valor.strip() == config.VALOR_AUSENTE:
        return config.VALOR_AUSENTE
    apenas_digitos = re.sub(r"\D", "", valor)
    return apenas_digitos if apenas_digitos else config.VALOR_AUSENTE


def limpar_e_validar(df: pd.DataFrame) -> pd.DataFrame:
    """Aplica toda a camada de normalização/validação sobre o dataframe bruto."""
    df = df.copy()

    df["nome"] = df["nome"].apply(limpar_texto)
    df["estabelecimento"] = df["estabelecimento"].apply(limpar_texto)
    df["uf"] = df["uf"].apply(normalizar_uf)
    df["crm"] = df["crm"].apply(normalizar_crm)
    df["cnes_estab"] = df["cnes_estab"].fillna(config.VALOR_AUSENTE).astype(str).str.strip()
    df["telefone_estab"] = df["telefone_estab"].apply(normalizar_telefone_e164)

    return df


def deduplicar(df: pd.DataFrame) -> pd.DataFrame:
    """Deduplica por chave composta (crm, uf).

    Registros sem CRM conhecido (VALOR_AUSENTE) não podem ser deduplicados
    com segurança por essa chave — nesse caso, a deduplicação cai para
    (nome, uf, cnes_estab) para não descartar profissionais distintos que
    por acaso compartilhem o mesmo nome.
    """
    df = df.copy()

    com_crm = df[df["crm"] != config.VALOR_AUSENTE].drop_duplicates(subset=["crm", "uf"])
    sem_crm = df[df["crm"] == config.VALOR_AUSENTE].drop_duplicates(
        subset=["nome", "uf", "cnes_estab"]
    )

    return pd.concat([com_crm, sem_crm], ignore_index=True)


def processar(df_bruto: pd.DataFrame) -> pd.DataFrame:
    """Pipeline completo da Fase 3: limpar -> validar -> deduplicar."""
    df_limpo = limpar_e_validar(df_bruto)
    df_final = deduplicar(df_limpo)
    return df_final.reset_index(drop=True)
