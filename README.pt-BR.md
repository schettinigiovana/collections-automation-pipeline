# Esteira automatizada de cobrança

[English version](README.md)

Pipeline em Python e SQL que junta dados do ERP e do CRM, encontra erros de faturamento, aplica réguas de cobrança e gera a fila de trabalho do dia.

**Na simulação, com dados sintéticos, o DSO e a inadimplência caem cerca de 35%.** O cenário foi calibrado para essa meta, então o número mostra o potencial do processo, não um resultado de empresa real. Veja [como ler esse resultado](#como-ler-os--35).

![DSO e inadimplência antes e depois na simulação](docs/simulation.svg)

## O problema

Muitas faturas atrasam por motivos que uma cobrança manual descobre tarde: duplicidade, tarifa errada, pagamento sem referência ou falta de um lembrete no momento certo. A esteira resolve primeiro o que é erro interno e só depois contata o cliente.

## Como funciona

```mermaid
flowchart LR
    ERP[ERP: faturas e pagamentos] --> SQL[Limpeza e conciliação em SQL]
    CRM[CRM: clientes e prazos] --> SQL
    TMS[Tarifas combinadas] --> SQL
    SQL --> Q{Erro interno?}
    Q -- Sim --> T[Tarefa interna]
    Q -- Não --> R[Régua por perfil de risco]
    R --> F[Fila de contatos e rascunhos]
    R -- Atraso crítico --> G[Análise do gestor]
    T --> C[Arquivo de tarefas para o CRM]
    F --> C
    G --> C
```

| Regra | Por que existe |
| --- | --- |
| Fatura duplicada é ignorada | Evita cobrar duas vezes |
| Diferença entre cobrado e combinado suspende a cobrança | O erro é nosso: pede correção ou credit memo |
| Pagamento sem fatura válida vira tarefa | Evita cobrar quem já pagou |
| Cliente recebe no máximo um contato por execução | Junta todas as faturas em uma mensagem |
| Etapa já registrada não se repete | Rodar duas vezes não gera cobrança dupla |
| Atraso crítico vai para um gestor | Bloqueio de crédito e ação legal são decisões humanas |

## Réguas

As etapas ficam em [`config/cadence.json`](config/cadence.json) e mudam sem mexer no código.

| Perfil | Etapas, em dias a partir do vencimento |
| --- | --- |
| Padrão | -7, +1, +7, +15, +30, +60, +90 |
| Alto risco | -10, +1, +5, +15, +45, +75 |

## Como rodar

Requer Python 3.10 ou mais recente.

```bash
pip install -e ".[dev]"
python -m collections_pipeline run --as-of 2026-12-31
python -m collections_pipeline simulate
pytest
```

Para guardar o histórico entre execuções, use `--db historico.db`.

| Arquivo em `outputs/` | Conteúdo |
| --- | --- |
| `aging.csv` | Saldo por cliente e faixa de atraso |
| `internal_tasks.csv` | Correções internas e casos para o gestor |
| `contact_queue.csv` | Quem contatar, por qual canal e em qual etapa |
| `message_drafts.md` | Rascunhos de email e roteiros de ligação, em inglês |
| `crm_tasks.csv` | Tarefas com `ExternalId`, prontas para mapear no CRM |

## Como ler os -35%

A simulação aplica dois processos, manual e automatizado, às mesmas 3.000 faturas sintéticas. O comportamento dos clientes é igual nos dois.

| O que foi ligado | DSO | Inadimplência |
| --- | --- | --- |
| Só a régua | -23% | -33% |
| Só a validação de faturamento | -10% | 0% |
| Só a baixa de pagamentos | -6% | -4% |
| **Tudo junto** | **-35%** | **-35%** |

Médias de 20 carteiras aleatórias. Com tudo junto, a variação foi de -37% a -34% no DSO e de -40% a -29% na inadimplência.

- **DSO:** contas a receber no fim do mês ÷ faturamento dos últimos 90 dias × 90.
- **Inadimplência:** parcela do valor faturado ainda sem pagamento 90 dias após o vencimento.
- **Premissas:** estão no início de [`simulation.py`](src/collections_pipeline/simulation.py). São estimativas ajustadas para a meta de 35%, não medições. Para estimar o efeito em uma empresa, troque-as pelos dados dela.

## Limites

- Não há conexão ao vivo com ERP ou CRM. A entrada e a saída são arquivos CSV.
- Nenhuma mensagem é enviada. O projeto gera rascunhos.
- Todas as empresas, pessoas e valores são fictícios.

## Próximos passos

- Conectar a API de um ERP e de um CRM em ambiente de teste
- Registrar promessas de pagamento e pausar a régua até a data combinada
- Criar um painel no Power BI a partir dos arquivos de saída
