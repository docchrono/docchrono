# Local processing and sharing

The built-in pipeline processes documents on the machine running Python. Installing packages,
running a dependency audit and installing a test browser can use the network. The default
pipeline requires no online model, telemetry or API key. A Python adapter runs with the
process's permissions. Review its code, models, licenses, caches and network behavior before
using real documents. A conformance declaration cannot enforce isolation.

## Before opening files

- Keep originals read-only. Work in a dedicated directory with restricted access and
  backups appropriate to the material. Keep outputs outside the source tree.
- Built-in limits cover traversal, file size, text, DOCX expansion, PDF layout records
  and candidate comparisons. Saved cases have byte, nesting and record budgets. Large or
  malformed files and long review histories can still consume significant memory and time.
  Run untrusted inputs under a low-privilege account with OS-level time, memory, network
  and filesystem limits. Inspect unsupported, encrypted and OCR-required inputs separately.
- Treat embedded instructions, hyperlinks, HTML and attachments as untrusted data.
  Never authorize tools or remote processing from document instructions. Any future model
  adapter needs explicit consent for the data sent and a retention policy.
- A hash helps detect corruption. An offset lets a reader verify a passage against stored
  text. Neither establishes authorship, authenticity or whether an interpretation is correct.
  Locally entered reviewer names and times are self-reported.

## Local browser session

`docchrono review` opens one case on `127.0.0.1` with a random port and a private URL.
The page uses packaged assets, requests source text by document ID and renders text as text.
The server checks the host, requires the session token for case access and checks the origin
on changes. No file browser is exposed. Keep the URL, terminal scrollback and screen
recordings private. Stop the process with Ctrl+C when finished.

Use a trusted local browser profile. Browser extensions, history, downloads and local users
can expose material. Never publish or tunnel the port. The local server lacks accounts,
transport encryption, multi-user permissions and hostile-client isolation.
See [Python's local HTTP server guidance](https://docs.python.org/3/library/http.server.html).

Case saves use a temporary file next to the destination and flush it before replacing or
linking it. New exclusive saves need filesystem support for hard links. Cleanup is attempted
after failure. Check for leftovers after a crash. Reports and browser downloads persist until
you remove them. Check synchronized folders, OS temporary storage, backups, screenshots and
terminal logs separately. The project provides no secure-erasure guarantee.

## Choose a disclosure level

| Artifact | What remains | What you lose |
| --- | --- | --- |
| Full case JSON | Extracted document text, path references, metadata, offsets, names, identifiers, decisions, notes and reasons | Keep original file bytes separately for independent verification. |
| `Case.save_sanitized` | Evidence quotations, identifiers, names, metadata, source paths and review history can remain | Removes document bodies and offset maps. Cannot recheck quotes against full text, select new passages or use this for revision carryover. |
| CSV or HTML | Source basenames, participant descriptions, dates, IDs, review content and flags. Optional evidence quotations. | No full bodies, parser metadata or dedicated absolute path fields. Reports cannot reconstruct a case. |
| Independently de-identified dataset | Only fields approved after a separate disclosure review | DocChrono provides no automatic anonymization. |

**Omitting quotes still allows source-derived descriptions, date phrases and reviewer notes.**
Free text can repeat a path or disclose an entire sentence. Open the actual export and check
every row. Obtain permission before sharing. Use synthetic passages for public reports.

### Check individual fields

```sh
python -m docchrono.cli export contract-demo/reviewed.json -o share.csv --preview --json
```

Preview lists the fields and counts without writing the report. It cannot detect personal
information. The browser's **Export** dialog offers the same quotation choice.
The [scripted example](../examples/contract-review/) opts into quotations of synthetic material.

| Field group | Possible disclosure |
| --- | --- |
| `revision`, `schema`, `processing`, `pending`, `quotes` | Case correlation, processing gaps and unresolved work |
| `event_id`, `claim_id`, `title`, `predicate`, `kind`, `participants`, `polarity`, `modality` | People, roles, document assertions, denials and allegations |
| `original_time`, `start`, `end`, `precision`, `timezone`, `times` | Dates, source phrases, offsets and anchor evidence |
| `document_id`, `sources`, `source_relation`, `evidence_id`, `raw_start`, `raw_end`, `page`, `paragraph`, `field`, `quote` | File identity, passage location and optional exact text |
| `record`, `status`, `basis`, `decision_id`, `reason`, `opposing_claims`, `flags`, `targets`, `note`, `actor`, `recorded_at` | Who reviewed what, questions, decisions and unresolved disagreement |

HTML escapes untrusted values and uses internal fragment links. It contains no scripts
or remote assets. CSV quotes all cells and prefixes an apostrophe for formula-like values
including leading controls or whitespace and compatibility forms of `=`, `+`, `-` and `@`.
This changes the presentation value. Import columns as text and recheck after saving from
a spreadsheet. Spreadsheet programs can change quoting and interpret formulas differently.
See [OWASP's CSV injection guidance](https://owasp.org/www-community/attacks/CSV_Injection).
Use full JSON to preserve exact values.

[Report a vulnerability privately](../SECURITY.md) if these boundaries fail.
