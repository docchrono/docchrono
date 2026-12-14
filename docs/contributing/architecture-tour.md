# Follow a claim through a case

[`Case.build()`](../../src/docchrono/case.py) runs the
[`Pipeline`](../../src/docchrono/advanced/pipeline.py). Start with the
synthetic [approval notice](../../tests/fixtures/mini_case/approval.txt) to
follow a single source through the pipeline.

1. The [ingestor](../../src/docchrono/ingestion/ingestor.py) hashes the file's
   bytes and picks a loader by its suffix. It keeps the raw extracted text
   and builds a map from normalized character boundaries to raw boundaries.
2. The [standard extractor](../../src/docchrono/extraction/standard.py) emits
   candidates for mentions, times, and claims. Candidates carry offsets into
   the normalized text. The [extraction engine](../../src/docchrono/extraction/engine.py)
   validates each batch, then uses the offset map to attach exact raw quotes
   and creates evidence, mention, and claim records.
3. The [resolver](../../src/docchrono/resolution/resolver.py) groups mentions
   into entities and derives provisional events and relationships from
   eligible claims. The [timeline](../../src/docchrono/views/timeline.py)
   presents the events, and the [graph](../../src/docchrono/views/graph.py)
   links evidence and records.
4. The [review book](../../src/docchrono/review/book.py) exposes pending items
   and creates decisions. Applying a decision returns a new `Case` and
   preserves the earlier snapshot.

The [provenance contract](../provenance.md) explains the guarantees to preserve
when changing any stage. To extend the pipeline, start with the
[loader](adding-a-loader.md) or [extractor](adding-an-extractor.md) tutorial.
