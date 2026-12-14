# Was Contract #428 approved before payment?

This fictional file is a guided review of six inputs. The records disagree on approval.
The ledger distinguishes a deposit from settlement. The exercise shows how to preserve
both accounts and record what the rules missed. It cannot establish who authorized payment.

![DocChrono showing a chronology and the selected passage in the purchasing minutes](../../docs/images/contract-review.png)

## Run the example

Use the **0.2 development checkout**. Follow the [environment setup](../../CONTRIBUTING.md#development-setup)
from the repository root. Use `.venv/bin/python` on macOS or Linux and
`.\.venv\Scripts\python.exe` on Windows in place of `python` if the environment is inactive.

```sh
python examples/contract-review/run.py contract-demo
python -m docchrono.cli review contract-demo/opening.json -o contract-demo/my-review.json
```

Choose a new directory each run. The [script](run.py) builds the [inputs](inputs/),
saves the original, applies six decisions attributed to **Scripted walkthrough**,
reloads the result and writes two reports with the fictional quotations included.
No browser is required to run the first command. The second opens a fresh local review.
Keep its link private. Stop it with Ctrl+C after saving.

| File inside `contract-demo` | What to inspect |
| --- | --- |
| `opening.json` | Five distinct documents, eight claims and five provisional events |
| `reviewed.json` | The recorded decisions, ten claims including history and six events |
| `chronology.html` | A report anyone can open locally in a browser |
| `chronology.csv` | Evidence rows and a register of sources, review items and decisions |

## Try the decisions yourself

1. In **Sources**, check the two identical copies of the minutes. Record the objection as
   a revision of the original minutes. Its March 5 document date differs from the March 3
   event date.
2. In **Chronology**, select the affirmative approval. Use **Accept** if the wording
   matches. Give a reason that another reader can check.
3. Open the **Review queue** and compare the two approval passages. Mark the accounts
   potentially conflicting. A name match alone cannot identify the signer. Leave identity
   open unless you have evidence.
4. Choose the March 9 payment. Use **Correct** and extend the passage through
   “Only the deposit was included in this entry.” Change the predicate to `DEPOSIT_PAID`.
   The old `PAID` claim remains in history.
5. Use **+ Add claim** on the ledger. Find the exact passage “The balance cleared on
   March 11, 2026.” Set `SETTLED`, use `object` for the role and `The balance` for the
   literal. Add the phrase `March 11, 2026`, precision `DAY`, start `2026-03-11`.
6. Add a note to the ledger requesting independent confirmation of settlement.
   **Save copy** writes your review. Inspect the **History** and **Export** disclosures.

Compare your file with the scripted one. Different reasons or exact selections can give your
decisions different IDs. The object of the exercise is a traceable interpretation.

```sh
python -m docchrono.cli diff contract-demo/opening.json contract-demo/my-review.json
python -m docchrono.cli inspect contract-demo/reviewed.json --json
python -m pytest tests/test_contract_review.py
```

## What stays open

The scripted result has **14 pending items**. The filing stays undated, the sender and
recipient fields only record addresses, and the apparent duplicate names still need review.
The correspondence dates “yesterday” from the outer Date header. The ledger never ties its
invoice to the contract by number. Check this connection independently before drawing a
conclusion about payment.

[Expected counts](expected.json) make this example reproducible. Use the
[benchmark](../../benchmarks/reports/) to study extraction errors and the
[pilot guide](../../docs/pilot.md) for an independent review task. All six files were
written for this example and may be redistributed under the [project license](../../LICENSE).
