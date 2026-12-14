# Add an extraction regression fixture

Start with a short original synthetic passage that reproduces the behavior. Keep one detail that lets a reviewer distinguish a correct proposal from the reported bug. For example, leave the sender and addressee in an email header while removing any delivery statement.

1. Check the [dataset card](../../benchmarks/dataset-card.md) before using third-party text. Keep private source documents out of the repository and public issues.
2. Copy [the example manifest](../../benchmarks/data/example.json) to a new fixture. Use matching case and family IDs for a new independent case and assign it to the development split. Keep copies and variants of existing cases in the same source family and split.
3. Write the expected evidence quotes and source claims using the [annotation guide](../../benchmarks/annotation-guide.md). Add a negative control when the bug is an unsupported assertion. Check for the unexpected claim as well as the expected output.
4. Validate and run the fixture from the repository root.

~~~console
python -m benchmarks.scorer --validate --dataset benchmarks/data/example.json
python -m benchmarks.scorer --dataset benchmarks/data/example.json
python -m pytest -q tests/test_benchmarks.py
~~~

The example should report two fully processed sources, one matching payment proposal, and one quiet negative control. Use your own manifest path in the first two commands after replacing the example inputs.

Add a focused regression test through `Case.build`. Assert the observable proposal, its excluded counterpart, or a failure code with its source evidence. In your change description, include the focused command, the failure you observed before the fix, and the source rights basis. A fixture that becomes part of the benchmark needs review for source provenance and annotation quality. Keep example and regression changes separate from changes to the versioned corpus unless the corpus behavior itself is under review.
