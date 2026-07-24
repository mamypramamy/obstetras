"""Orquestrador do pipeline de obstetras/ginecologistas (base CNES/DATASUS).

Executa, em sequência:
  Fase 1 — extração do CNES por UF (extractor_cnes.py), com checkpoint
           resumível em JSON Lines (checkpoints/extracao_progress.jsonl);
  Fase 3 — limpeza, normalização e deduplicação (validator.py).

Ao final, grava `output/obstetras_brasil_enriquecido.csv` e `.json`, e
imprime um resumo de execução no terminal.

Uso:
    python main.py
    python main.py --ufs SP RJ MG   # restringe a UFs específicas
    python main.py --sem-retomar    # ignora checkpoint e reprocessa tudo
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

import pandas as pd

import config
import extractor_cnes
import validator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("main")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pipeline de dados de obstetras/ginecologistas (CNES).")
    parser.add_argument(
        "--ufs",
        nargs="+",
        default=None,
        help="Lista de UFs a processar (padrão: todas as 27).",
    )
    parser.add_argument(
        "--sem-retomar",
        action="store_true",
        help="Ignora o checkpoint existente e reprocessa todas as UFs do zero.",
    )
    return parser.parse_args()


def imprimir_resumo(df_bruto: pd.DataFrame, df_final: pd.DataFrame, tempo_total: float) -> None:
    total_bruto = len(df_bruto)
    total_final = len(df_final)
    com_telefone = int((df_final["telefone_estab"] != config.VALOR_AUSENTE).sum()) if total_final else 0
    com_crm = int((df_final["crm"] != config.VALOR_AUSENTE).sum()) if total_final else 0
    taxa_telefone = (com_telefone / total_final * 100) if total_final else 0.0
    taxa_crm = (com_crm / total_final * 100) if total_final else 0.0

    print("\n" + "=" * 70)
    print("RESUMO DE EXECUÇÃO — Pipeline Obstetras/Ginecologistas (CNES)")
    print("=" * 70)
    print(f"Tempo total de execução:          {tempo_total:.1f}s")
    print(f"Registros brutos extraídos (CNES): {total_bruto}")
    print(f"Registros após dedup/validação:    {total_final}")
    print(f"Com telefone de estabelecimento:   {com_telefone} ({taxa_telefone:.1f}%)")
    print(f"Com número de registro (CRM):      {com_crm} ({taxa_crm:.1f}%)")
    print(f"Arquivo CSV final:                 {config.OUTPUT_CSV_FINAL}")
    print(f"Arquivo JSON final:                {config.OUTPUT_JSON_FINAL}")
    print("=" * 70 + "\n")


def main() -> int:
    args = parse_args()
    inicio = time.monotonic()

    logger.info("=== Fase 1: extração CNES ===")
    try:
        df_bruto = extractor_cnes.extrair_base_cnes(
            ufs=args.ufs, retomar=not args.sem_retomar
        )
    except Exception:
        logger.exception("Falha irrecuperável na Fase 1 (extração CNES).")
        return 1

    if df_bruto.empty:
        logger.warning("Nenhum registro extraído do CNES. Encerrando sem gerar saída final.")
        return 0

    logger.info("=== Fase 3: limpeza, validação e deduplicação ===")
    try:
        df_final = validator.processar(df_bruto)
    except Exception:
        logger.exception("Falha irrecuperável na Fase 3 (validação).")
        return 1

    df_final.to_csv(config.OUTPUT_CSV_FINAL, index=False)
    df_final.to_json(config.OUTPUT_JSON_FINAL, orient="records", indent=2, force_ascii=False)

    tempo_total = time.monotonic() - inicio
    imprimir_resumo(df_bruto, df_final, tempo_total)

    return 0


if __name__ == "__main__":
    sys.exit(main())
