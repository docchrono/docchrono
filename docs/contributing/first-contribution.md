# Add an extraction regression test

In this exercise, you build a synthetic case and add one test that checks the
exact quote for a negated approval. Use the checkout and virtual environment
from the [development setup](../../CONTRIBUTING.md#development-setup).

1. Run DocChrono on the existing three-document fixture. In a POSIX shell, use
   the first command. In PowerShell, use the second.

   ```sh
   .venv/bin/python -m docchrono.cli build tests/fixtures/mini_case --json
   ```

   ```powershell
   .\.venv\Scripts\python.exe -m docchrono.cli build tests/fixtures/mini_case --json
   ```

   Confirm the summary contains `"complete": true` and `"documents": 3`.

2. Add this function to
   [`tests/extraction/test_standard.py`](../../tests/extraction/test_standard.py).
   It uses the file's existing imports and its `document()` fixture helper.

   ```python
   def test_negated_approval_retains_exact_evidence() -> None:
       text = "Alice Smith did not approve Contract #A-123."
       result = ExtractionEngine.standard().extract([document(text)])
       (claim,) = (claim for claim in result.claims if claim.kind == ClaimKind.EVENT)
       assert claim.polarity == Polarity.NEGATED
       span = next(span for span in result.evidence_spans if span.id in claim.evidence_span_ids)
       assert span.quote == "Alice Smith did not approve Contract #A-123"
       assert text[span.raw_start : span.raw_end] == span.quote
   ```

3. Run the new test. Confirm pytest reports one passing test.

   ```sh
   .venv/bin/python -m pytest tests/extraction/test_standard.py -k negated_approval_retains_exact_evidence
   ```

   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/extraction/test_standard.py -k negated_approval_retains_exact_evidence
   ```

4. Change the expected literal quote temporarily by removing the word
   `not`. Rerun the command and confirm pytest reports an assertion failure.
   Restore the quote and rerun the command. The test should pass again.

Follow the [architecture tour](architecture-tour.md) to see how the claim and
its evidence reach the chronology and review queue. For your first pull
request, look for a small open issue and adapt the exercise to a case the
current tests do not cover.
