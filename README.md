# Pipeline de dados — Obstetras/Ginecologistas (base CNES/DATASUS)

Pipeline em Python que extrai, do **CNES** (Cadastro Nacional de
Estabelecimentos de Saúde — base pública do DATASUS, com reuso aberto e sem
autenticação), os médicos com CBO `225250` ("Médico ginecologista e
obstetra"), cruza com o estabelecimento onde atuam e gera um CSV/JSON
limpo e deduplicado.

## Sobre o escopo (leia antes de rodar)

O pedido original incluía uma "Fase 2" de enriquecimento via scraping de
Doctoralia, Google Business e sites de clínica, com rotação de user-agent e
proxy para evitar bloqueios. **Essa fase não foi implementada** e o motivo é
direto: são técnicas de evasão de bloqueio anti-bot aplicadas a coleta em
massa de dados pessoais (telefone/e-mail) de todos os médicos de uma
especialidade no país inteiro, contra os Termos de Uso dessas plataformas, e
com implicações reais de LGPD — o fato de um dado estar visível publicamente
numa página não autoriza automaticamente sua reextração em massa para uma
nova base, com uma nova finalidade. Por isso este pipeline entrega apenas o
que é dado aberto governamental (CNES) mais uma camada de limpeza — sem
nenhuma rotina de scraping de terceiros.

Se em algum momento fizer sentido validar/enriquecer contra o CFM (registro
oficial de RQE), isso deve ser uma consulta pontual, de baixo volume, sobre
CRMs que você já tem — não um crawler. Não incluí esse conector porque não
consegui confirmar de forma confiável a estrutura atual da busca pública do
CFM a partir deste ambiente (acesso à web bloqueado no sandbox); antes de
implementar isso, verifique manualmente o endpoint/formato de busca vigente.

## Limitações conhecidas dos dados do CNES

- O campo de **CRM** nem sempre está presente com o mesmo nome de coluna em
  todas as competências do CNES — o extrator tenta resolver por uma lista de
  aliases (`REGISTRO`, `NU_REGISTRO`, `CRM`, ...) e marca `N/A` quando não
  encontra. **Confira a amostra inicial** antes de confiar 100% nesse campo.
- `telefone_estab` é o telefone **do estabelecimento de saúde**, como
  cadastrado pelo próprio estabelecimento no CNES — não é necessariamente o
  telefone direto do consultório do médico.
- A base é publicada pelo DATASUS com defasagem de 1–2 meses. Ajuste
  `ANO_COMPETENCIA`/`MES_COMPETENCIA` em `config.py` para a competência mais
  recente disponível em
  https://cnes.datasus.gov.br/pages/downloads/arquivosBaseDados.jsp

## Estrutura

```
config.py           -> CBO alvo, UFs, competência, caminhos de saída
extractor_cnes.py    -> Fase 1: baixa PF+ST do CNES via pysus, filtra e cruza
validator.py          -> Fase 3: normalização, validação, deduplicação
main.py               -> orquestrador (Fases 1 + 3), checkpoint e log de resumo
requirements.txt
```

## Instalação

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Execução

```bash
# Roda para as 27 UFs (pode demorar — a base CNES é grande por estado)
python main.py

# Restringir a algumas UFs (bom para testar antes de rodar o país todo)
python main.py --ufs SP RJ MG

# Ignorar checkpoint e reprocessar tudo do zero
python main.py --sem-retomar
```

O processo salva progresso incrementalmente em
`checkpoints/extracao_progress.jsonl` e em `output/base_medicos_cnes.csv`
(um append por UF concluída) — se a execução for interrompida (rede, etc.),
rodar `python main.py` de novo retoma de onde parou automaticamente.

## Saída

- `output/base_medicos_cnes.csv` — dado bruto da Fase 1 (antes da limpeza)
- `output/obstetras_brasil_enriquecido.csv` — dataset final
- `output/obstetras_brasil_enriquecido.json` — mesmo dataset em JSON

Colunas do dataset final: `nome`, `crm`, `uf`, `estabelecimento`,
`cnes_estab`, `telefone_estab` (em E.164, ex.: `+5511987654321`, ou `N/A`
quando não disponível/inválido).

## Testes rápidos (sem rede)

`validator.py` e a resolução de colunas de `extractor_cnes.py` não dependem
de rede e podem ser exercitados com dados sintéticos:

```bash
python3 -c "
import pandas as pd, validator
df = pd.DataFrame([{'nome':'joao silva','crm':'123-SP','uf':'sp',
    'estabelecimento':'clinica x','cnes_estab':'1','telefone_estab':'(11) 91234-5678'}])
print(validator.processar(df))
"
```
