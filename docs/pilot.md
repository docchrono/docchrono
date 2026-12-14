# Evaluate a reviewed chronology

**Status.** The scripted example and browser test exercise the development software.
Independent completion, repeat use, review time and usefulness have yet to be measured.
This is an invitation for three to five procurement, audit or contract operations reviewers
and a second reader to try a bounded task. Participation is voluntary.

## Task for a reviewer

Use a local checkout and a copy of the [six synthetic inputs](../examples/contract-review/inputs/).
For a first attempt, skip the worked solution. Start the timer before setup. Use the
[installation guide](getting-started.md) to install the project, then build the case directly.

```sh
python -m docchrono.cli build examples/contract-review/inputs --strict -o pilot-opening.json
python -m docchrono.cli review pilot-opening.json -o pilot-review.json
```

Prepare a chronology that answers who approved, signed, submitted, filed and paid, and when.
Show which sources disagree. Check whether any invoice entry represents the full amount.
Preserve uncertainty, repair mistaken or missing interpretations, save, reopen and export
a report for a second reader. Use no live maintainer help on the first attempt. If you get
stuck, record the step and any assistance you needed. That result matters too.

Give the second reader the synthetic inputs and the report, with permission to inspect them.
Can they find every supporting passage and distinguish each source's words from the
reviewer's conclusions without installing DocChrono?

### Reader checklist after the attempt

- Match each claim to a passage. Record **supported**, **partly supported**, **unsupported**
  or **unclear**. Check role, object, polarity, modality, attribution and date separately.
- Identify missing material events, unsupported assumptions and serious errors, including
  false identity merges, dates assigned to the wrong event or an unacknowledged denial.
- Check the duplicate minutes, disputed approval, undated filing, difference between
  deposit and settlement and the limits of email headers. Treat an unsupported link from
  an invoice to a contract as an open question. Compare with the
  [scripted interpretation](../examples/contract-review/) only after the review.
- Record which rows require another look. The deliverable passes when every included claim
  can be checked, unresolved items stay visible and the reader finds no unaddressed serious
  error. Agree on domain-specific completeness criteria before testing a different file.

## Compare effort fairly

Use the same source set, deliverable and reader rubric for a spreadsheet with a document
viewer, a small deterministic script with manual checking, and DocChrono. Add an existing
chronology tool or a competently configured model workflow only when the tasks are comparable
and the data permissions allow it. Check every proposal. Rotate the order across reviewers
to reduce learning effects. Report skipped comparisons and assistance.

| Record for each attempt | Include |
| --- | --- |
| Setup | Build identifier, operating system, familiarity, workflow, task order and help |
| Effort | Minutes for setup, import, failure recovery, verification, corrections and export |
| Quality | Reader ratings, omissions, serious errors, reopened sources and unresolved items |
| Revision | Corrections, manual additions, decisions needing revalidation, save or export failures |
| Outcome | Completion without assistance, second reader's result and whether a second case was attempted |

For a second case, use only material you may process locally. Keep case files, organization
names, identifiers and source text private. Share a short aggregate account in
[Discussions](https://github.com/docchrono/docchrono/discussions/categories/general).
Include the bottleneck, how it affected the task and one requested change. The project
collects no in-app analytics. Obtain separate consent before attributing feedback, quoting
a participant or publishing a case study.

## Decision after the pilot

Publish the sample size, failures, limitations, changes made and results of a repeat task.
Expand the application when repeated use saves effort at acceptable quality. If developers
mainly reuse evidence and review APIs, prioritize those. If another tool already handles
the task well, investigate a narrow integration. Pause expansion when users cannot finish
or maintainers cannot support the review queue. A pilot result belongs beside the
[extraction benchmark](../benchmarks/reports/) as a separate measure.
