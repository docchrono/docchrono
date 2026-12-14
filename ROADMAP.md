# DocChrono roadmap

The current question is whether a reviewer can produce a useful, checkable contract chronology
from a small set of English documents. The development build is alpha. The
[released examples](docs/use-cases.md) remain on 0.1.0.

## Now

| Work | Owner | How we will check it |
| --- | --- | --- |
| [Review the contract workflow](docs/adr/0007-manual-interpretations.md) | [@1aifanatic](https://github.com/1aifanatic) | An unassisted reviewer corrects and adds a claim, saves and exports. A second reader checks each passage. [Join the pilot in #16](https://github.com/docchrono/docchrono/issues/16) and record effort and failures using the [pilot guide](docs/pilot.md). |
| [Check identity and dates](docs/adr/0004-conservative-identity.md) | [@1aifanatic](https://github.com/1aifanatic) | [Annotate eight passages in #15](https://github.com/docchrono/docchrono/issues/15) before reading the [versioned results](benchmarks/reports/). Log disagreements, false splits and missed dates before revising labels. |
| [Verify safe upgrades](docs/adr/0011-case-schema.md) | [@1aifanatic](https://github.com/1aifanatic) | Load the 1.0 fixture, reproduce the installed example, and show that moving a passage requires revalidation. Check the [release gates](docs/release.md). |

[Find an available issue](https://github.com/docchrono/docchrono/issues?q=is%3Aopen+is%3Aissue+label%3Aready).
Each ready issue names a reviewer. The [first contribution guide](docs/contributing/first-contribution.md)
starts with a single test. The [maintainer](MAINTAINERS.md) aims for weekly triage.

The first five tasks cover [CLI errors](https://github.com/docchrono/docchrono/issues/10),
[negation](https://github.com/docchrono/docchrono/issues/11),
[ambiguous time zones](https://github.com/docchrono/docchrono/issues/12),
[multiline CSV notes](https://github.com/docchrono/docchrono/issues/13) and
[adapter offsets](https://github.com/docchrono/docchrono/issues/14). Check the issue before
starting so you can see whether someone is already working on it.

## Next

- Publish an anonymized pilot summary with permission, including unresolved tasks and
  whether someone returned for a second case. Address the most costly failure first.
- Test the [adapter guides](docs/contributing/adding-an-extractor.md) with an external
  developer and record missing steps.
- Review extraction changes against the fixed corpus and extend evaluation with new,
  rights-cleared source families. Keep previous scores available.

## Later

Consider one optional parser or model adapter and one external export when a pilot identifies
a concrete need. Require a maintainer, licensing and network disclosures, a measured benefit
and preservation of uncertainty. Evaluate any near-duplicate rule before exposing it to users.

## Not planned

A hosted multi-user service, mandatory remote model, general document chatbot, custom OCR engine,
automatic truth scores and a graph-first interface are outside the current scope. The standard
library remains local and basic evidence verification stays open source.
