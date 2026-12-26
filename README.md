# Painel de Transportes SAP — simulador offline

Projeto demonstrativo para portfólio: valida e analisa um **inventário CSV fictício** de eventos de importação de transportes, inspirado em conceitos de STMS. O objetivo é ilustrar parsing, validação de dados, regras transparentes, CLI e testes automatizados em Python.

> **Não se conecta ao SAP, não consulta STMS, não executa importações nem automatiza mudanças.** Não representa ferramenta oficial SAP nem substitui verificações em ambiente, logs ou histórico do STMS. Dados do exemplo são inteiramente sintéticos.

## Requisitos

- Python 3.10 ou superior
- Nenhuma dependência externa (somente biblioteca padrão)

## Uso

Execute a partir da pasta do projeto:

```bash
python -m painel_transportes_sap analyze dados/inventario_ficticio.csv
python -m painel_transportes_sap validate dados/inventario_ficticio.csv
python -m painel_transportes_sap analyze dados/inventario_ficticio.csv --format json
```

Para utilizar a CLI em uma automação de validação local e retornar código `1` quando houver findings:

```bash
python -m painel_transportes_sap analyze dados/inventario_ficticio.csv --fail-on-findings
```

Códigos de saída: `0` execução normal; `1` findings quando `--fail-on-findings` for usado; `2` arquivo inválido/erro de leitura. Findings não provocam falha por padrão.

## CSV esperado

Codificação UTF-8 (BOM também aceito), delimitador vírgula e cabeçalho obrigatório:

| Coluna | Uso |
|---|---|
| `request_id` | Identificador fictício da request; obrigatório. |
| `description` | Descrição livre. |
| `owner` | Responsável fictício. |
| `source_system` | Sistema de origem, por exemplo `DEV`. |
| `target_system` | Destino usado para agrupar a análise de ordem, por exemplo `QAS`. |
| `import_status` | Estado do evento. Estados de sucesso reconhecidos: `imported`, `success`, `sucesso`, `importado`; pendentes e falhas não entram nas regras de reimportação/ordem. |
| `imported_at` | Data/hora ISO 8601; vazia para eventos sem horário. |
| `return_code` | Inteiro opcional. A demonstração sinaliza `4`, `8` e `12`. |
| `sequence` | Inteiro opcional que representa a ordem de referência informada no CSV. |

Colunas extras são aceitas e ignoradas. `request_id`, `source_system`, `target_system` e `import_status` não podem estar vazios. Data/hora, sequência e RC vazios são aceitos quando não aplicáveis; valores preenchidos precisam ser válidos.

## Regras de análise

1. **RC de importação:** RC 4 gera aviso; RC 8 e 12 geram finding de erro. O programa não interpreta logs STMS; a classe de retorno serve como triagem ilustrativa e deve ser conferida na documentação e no log real.
2. **Possível reimportação/retorno:** duas ou mais linhas com o mesmo `request_id` e status reconhecido como sucesso geram `REIMPORT_SUSPECTED`. Isso apenas sinaliza repetição no CSV, não prova que ocorreu reimportação no SAP.
3. **Possível inversão de ordem:** entre eventos bem-sucedidos do mesmo destino, com sequência numérica e horário preenchidos, compara sequência crescente com horário. Se uma sequência maior aparece estritamente antes de uma menor, gera `ORDER_MISMATCH`. Empates de sequência ou horário não são declarados inversões. A ordem informada é uma heurística, não uma dependência real entre requests.
4. Status desconhecidos são preservados e avisados; não são considerados sucesso. O analisador não presume dependências, clientes, rotas, ambientes ou estado do SAP.

A saída indica as linhas de origem e apresenta resultados em texto ou JSON. Findings significam “revisar”, não diagnóstico ou autorização de mudança.

## Testes

```bash
python -m unittest discover -s tests -v
```

Cobertura dos comportamentos principais: duplicidade/reimportação suspeita, inversão de sequência, RCs 4/8/12, cabeçalho incompleto, inteiro inválido e evento pendente.

## Estrutura

```text
painel-transportes-sap/
├── dados/inventario_ficticio.csv
├── painel_transportes_sap/
│   ├── __init__.py
│   ├── __main__.py
│   ├── analyzer.py
│   └── cli.py
├── tests/test_analyzer.py
└── README.md
```

## Transparência

Projeto demonstrativo criado com assistência de inteligência artificial. Os nomes, identificadores, ambientes, datas e eventos no CSV são inventados para fins de teste; não há dados de clientes, credenciais ou informações pessoais. Revise e adapte antes de publicar ou usar profissionalmente. Nenhuma conexão ou automação real SAP foi implementada.
