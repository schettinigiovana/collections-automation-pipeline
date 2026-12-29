# Automated collections pipeline

[Versão em português](README.pt-BR.md)

A Python and SQL pipeline that combines ERP and CRM data, finds billing errors, applies dunning cadences and builds the daily collections queue.

**In a simulation with synthetic data, DSO and delinquency both fall by about 35%.** The scenario was calibrated to that target, so the number shows the potential of the process, not a real company result. See [how to read this result](#how-to-read-the--35).

![Simulated DSO and delinquency before and after](docs/simulation.svg)

## How it works

1. **Clean and reconcile.** SQL views remove duplicates, fix customer IDs, apply payments and compare billed amounts with agreed rates.
2. **Fix our errors first.** Rate discrepancies, credits and unapplied cash become internal tasks. Disputed invoices are not chased.
3. **Apply the cadence.** Each invoice gets a step based on days past due and customer risk. Each customer gets one contact per run at most.
4. **Hand off.** The pipeline writes a contact queue, message drafts and a task file ready to map to a CRM. Critical cases go to a manager.

Cadences live in [`config/cadence.json`](config/cadence.json). An action log prevents the same step from running twice.

## Run it

Requires Python 3.10 or later.

```bash
pip install -e ".[dev]"
python -m collections_pipeline run --as-of 2026-12-31
python -m collections_pipeline simulate
pytest
```

Use `--db history.db` to keep the action log between runs.

## Outputs

`run` creates these files in `outputs/`:

- `aging.csv`: balance by customer and aging bucket
- `internal_tasks.csv`: billing fixes and cases for a manager
- `contact_queue.csv`: who to contact, by which channel and at which step
- `message_drafts.md`: email drafts and call scripts
- `crm_tasks.csv`: tasks with an `ExternalId`, ready to map to a CRM

## How to read the -35%

The simulation applies a manual and an automated process to the same 3,000 synthetic invoices, with the same customer behavior.

| What is switched on | DSO | Delinquency |
| --- | --- | --- |
| Dunning cadence only | -23% | -33% |
| Billing validation only | -10% | 0% |
| Cash application only | -6% | -4% |
| **All together** | **-35%** | **-35%** |

These are averages of 20 random portfolios. With everything on, DSO ranged from -37% to -34% and delinquency from -40% to -29%.

- **DSO:** month-end receivables ÷ billing in the last 90 days × 90.
- **Delinquency:** share of the billed amount still unpaid 90 days after the due date.
- **Assumptions:** they are at the top of [`simulation.py`](src/collections_pipeline/simulation.py). They are estimates tuned to the 35% target, not measurements.

## Limits

- There is no live ERP or CRM connection. Input and output are CSV files.
- No message is sent. The project only writes drafts.
- All companies, people and amounts are fictional.
