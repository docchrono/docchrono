from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from docchrono import __version__
from docchrono.case import Case
from docchrono.domain import Event
from docchrono.errors import DocChronoError, PersistenceError
from docchrono.exports import export_csv, export_html, preview
from docchrono.persistence import save_case_data
from docchrono.review import Interpretation


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docchrono",
        description="Build source-linked chronologies and evidence graphs from documents.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build", help="analyze documents and optionally save the case")
    build.add_argument("sources", nargs="+", type=Path, help="files or directories to analyze")
    build.add_argument("-o", "--output", type=Path, help="write the case as deterministic JSON")
    build.add_argument(
        "--strict",
        action="store_true",
        help="stop when the first document cannot be processed",
    )
    build.add_argument("--json", action="store_true", help="print the summary as JSON")

    inspect = commands.add_parser("inspect", help="show a saved case summary")
    inspect.add_argument("case", type=Path)
    inspect.add_argument("--json", action="store_true", help="print the summary as JSON")

    timeline = commands.add_parser("timeline", help="print the timeline from a saved case")
    timeline.add_argument("case", type=Path)
    timeline.add_argument("--json", action="store_true", help="print timeline records as JSON")

    revise = commands.add_parser("revise", help="rebuild sources and revalidate prior decisions")
    revise.add_argument("case", type=Path)
    revise.add_argument("sources", nargs="+", type=Path, help="complete replacement set of inputs")
    revise.add_argument("-o", "--output", type=Path, required=True, help="new case file")
    revise.add_argument("--strict", action="store_true")
    revise.add_argument("--json", action="store_true")

    diff = commands.add_parser("diff", help="compare two saved revisions")
    diff.add_argument("case", type=Path)
    diff.add_argument("newer", type=Path)
    diff.add_argument("--json", action="store_true")

    export = commands.add_parser("export", help="write a CSV or self-contained HTML report")
    export.add_argument("case", type=Path)
    export.add_argument("-o", "--output", required=True, type=Path, help="new .csv or .html file")
    export.add_argument("--include-quotes", action="store_true", help="include selected passages")
    export.add_argument("--preview", action="store_true", help="describe fields without writing")
    export.add_argument("--json", action="store_true", help="print the disclosure summary as JSON")

    review = commands.add_parser("review", help="open a private local review workbench")
    review.add_argument("case", type=Path)
    review.add_argument("-o", "--output", type=Path, help="new case file for reviewed changes")
    review.add_argument("--previous", type=Path, help="saved case for the comparison view")
    review.add_argument("--no-browser", action="store_true", help="only print the private URL")

    return parser


def _summary(case: Case) -> dict[str, object]:
    failures = list(case.report.failures)
    for result in case.report.documents:
        failures.extend(result.failures)
    return {
        "complete": case.report.complete,
        "documents": len(case.documents),
        "source_references": len(case.source_references),
        "entities": len(case.entities),
        "claims": len(case.claims),
        "events": len(case.events),
        "relationships": len(case.relationships),
        "review_items": len(case.review.pending),
        "document_failures": len(failures),
        "failures": [{"code": failure.code, "stage": failure.stage} for failure in failures],
        "interpretations": dict(Counter(r.interpretation for r in case.report.documents)),
    }


def _print_summary(case: Case, *, as_json: bool) -> None:
    summary = _summary(case)
    if as_json:
        print(json.dumps(summary, sort_keys=True))
        return
    print(f"Documents processed: {summary['documents']}")
    print(f"People and organizations discovered: {summary['entities']}")
    print(f"Events discovered: {summary['events']}")
    print(f"Relationships discovered: {summary['relationships']}")
    print(f"Items needing review: {summary['review_items']}")
    if summary["document_failures"]:
        print(f"Document failures: {summary['document_failures']}")
    print(f"Chronology generated: {'yes' if case.report.complete else 'partial'}")
    print(f"Evidence graph generated: {'yes' if case.report.complete else 'partial'}")


def _event_sources(case: Case, event: Event) -> tuple[str, ...]:
    document_by_id = {document.id: document for document in case.documents}
    source_by_id = {source.id: source for source in case.source_references}
    names: set[str] = set()
    for span in case.evidence(event):
        document = document_by_id.get(span.document_id)
        if document is None:
            continue
        names.update(
            source_by_id[source_id].filename
            for source_id in document.source_reference_ids
            if source_id in source_by_id
        )
    return tuple(sorted(names, key=lambda value: (value.casefold(), value)))


def _timeline_record(
    case: Case, event: Event, states: dict[str, Interpretation]
) -> dict[str, object]:
    record = event.model_dump(mode="json")
    assert isinstance(record, dict)
    record["sources"] = list(_event_sources(case, event))
    record["interpretations"] = [
        {"claim_id": key, **states[key].model_dump(mode="json")} for key in event.claim_ids
    ]
    return record


def _print_timeline(case: Case, *, as_json: bool) -> None:
    events = case.timeline.all
    states = case.review.interpretations
    if as_json:
        print(
            json.dumps(
                [_timeline_record(case, event, states) for event in events],
                sort_keys=True,
            )
        )
        return

    for event in events:
        dates = [temporal.start for temporal in event.temporal if temporal.resolved]
        print(min(date for date in dates if date is not None) if any(dates) else "Undated")
        print(event.title)
        for key in event.claim_ids:
            print(f"{states[key].state} ({states[key].decision_id or states[key].basis})")
        sources = _event_sources(case, event)
        print(f"Sources: {', '.join(sources) if sources else '(unavailable)'}")
        print()


def _export(case: Case, output: Path, *, quotes: bool, dry_run: bool, as_json: bool) -> None:
    render = {".csv": export_csv, ".html": export_html}.get(output.suffix.lower())
    if render is None:
        raise PersistenceError("choose a new .csv or .html output")
    summary = preview(case, include_quotes=quotes)
    if not dry_run:
        content = render(case, include_quotes=quotes)
        try:
            with output.open("x", encoding="utf-8", newline="") as stream:
                stream.write(content)
        except FileExistsError as error:
            raise PersistenceError("output already exists, choose a new path") from error
        except OSError as error:
            raise PersistenceError("could not write the report") from error
        print(f"Saved: {output}", file=sys.stderr if as_json else sys.stdout)
    print(json.dumps(summary, sort_keys=True, indent=None if as_json else 2))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "review":
            import webbrowser

            from docchrono.workbench import Workbench

            try:
                with Workbench(args.case, output=args.output, previous=args.previous) as server:
                    print("Private review link (keep local). Stop with Ctrl+C.", flush=True)
                    print(server.url, flush=True)
                    if not args.no_browser:
                        webbrowser.open(server.url)
                    server.serve_forever()
            except KeyboardInterrupt:
                return 0
            except OSError as error:
                raise PersistenceError("could not start the local workbench") from error
            return 0
        if args.command == "revise":
            parent = Case.load(args.case)
            fresh = Case.build(args.sources, config=parent.config, strict=args.strict)
            child = parent.revise(fresh)
            saved = save_case_data(child.data, args.output, exclusive=True)
            print(f"Saved: {saved}", file=sys.stderr if args.json else sys.stdout)
            _print_summary(child, as_json=args.json)
            return 0 if child.report.complete else 2
        if args.command == "diff":
            diff = Case.load(args.case).diff(Case.load(args.newer)).model_dump(mode="json")
            if args.json:
                print(json.dumps(diff, sort_keys=True))
            else:
                for key, value in diff.items():
                    if key == "links":
                        value = [link for link in value if link["relation"] != "unchanged"]
                    if value or key == "changed":
                        print(key.replace("_", " ").capitalize(), json.dumps(value))
            return 0
        if args.command == "export":
            _export(
                Case.load(args.case),
                args.output,
                quotes=args.include_quotes,
                dry_run=args.preview,
                as_json=args.json,
            )
            return 0
        if args.command == "build":
            case = Case.build(args.sources, strict=args.strict)
            if args.output is not None:
                saved = case.save(args.output)
                print(f"Saved: {saved}", file=sys.stderr if args.json else sys.stdout)
            _print_summary(case, as_json=args.json)
            return 0 if case.report.complete else 2
        if args.command == "inspect":
            _print_summary(Case.load(args.case), as_json=args.json)
            return 0
        if args.command == "timeline":
            _print_timeline(Case.load(args.case), as_json=args.json)
            return 0
    except DocChronoError as exc:
        print(f"docchrono: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
