# When to use DocChrono

Start with a bounded collection of English records. The primary pilot asks **what do the
records say about approval, signature and payment?** Follow the
[contract review](../examples/contract-review/) through a correction, a missed event
and an export. [Help test whether the workflow saves effort](pilot.md).

## Examples and compatibility

The six separate repositories retain their original cases and their `docchrono==0.1.0`
pin. They demonstrate the released API. The new workbench, schema 2.0, email address
predicates and correction workflow live in the core development checkout.
Rebuild from inputs when comparing the two versions. Expect different results.

| Example | Use it for | Version and check |
| --- | --- | --- |
| [Reviewed contract](../examples/contract-review/) | Trace the deposit, read disputed approval and add settlement | 0.2 development, installed CLI, Python and Chromium |
| [Contract graph](https://github.com/docchrono/docchrono-contract-evidence-graph) | Inspect a graph built from an agreement and invoice | 0.1.0, Python |
| [CLI case file](https://github.com/docchrono/docchrono-cli-casefile) | Save, inspect and read a timeline from the terminal | 0.1.0, subprocess tests |
| [Compliance claims](https://github.com/docchrono/docchrono-compliance-claims) | Find statements supporting or challenging an assertion | 0.1.0, Python |
| [Incident timeline](https://github.com/docchrono/docchrono-incident-timeline) | Order narrative accounts while checking their dates | 0.1.0, Python |
| [Research archive](https://github.com/docchrono/docchrono-research-archive) | Review an archive with missing dates | 0.1.0, Python |
| [UiPath](https://github.com/docchrono/docchrono-uipath-examples) | Connect the Python bridge to a Windows workflow | 0.1.0, Python and static workflow checks. Run Studio separately to verify execution. |

The 0.1 rules can combine names and infer message actions from address headers. Read the
original evidence and [compatibility notes](compatibility.md) when interpreting those examples.

## What to evaluate

- **Current exploration** includes text archives, reproducible NLP exercises and embedding
  the [case API](getting-started.md) or [an adapter](contributing/adding-a-loader.md).
- **Possible pilots** include compliance evidence registers and incident narratives.
  A policy requirement cannot establish that an action happened. Preserve original logs
  for technical investigation. Test specialist terminology before extending to project notices.
- **Needs specialist validation** includes supervised legal chronology, insurance files,
  journalism, source protection and scanned archives. Avoid automatic decisions about
  liability, entitlement, fraud, compliance or misconduct.

For a few records, a spreadsheet and document viewer may be sufficient. A search index
can help when the immediate task is finding passages. A document parser can supply text
when extraction or OCR is the bottleneck. DocChrono addresses chronology review when the
reader needs to trace each entry back to text, preserve disagreements and revisit corrections.
There are no comparative speed or accuracy claims. See the [known limits](supported-behavior.md).
