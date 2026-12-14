# Governance

DocChrono is maintainer-led. The [current maintainer](MAINTAINERS.md) makes
release, repository access, and design decisions and records decisions with
consequences for users in the relevant issue, pull request, or
[architecture decision record](docs/adr/).

## Review and decisions

1. Report a reproducible problem or propose a specific change in an issue.
   Use the [private channels](MAINTAINERS.md) for security or conduct reports.
2. Discuss changes to case schemas, identity, security, licensing, or public
   APIs before implementation. Record expected behavior, alternatives,
   compatibility implications, and tests.
3. Open a focused pull request with evidence from relevant tests. The
   maintainer reviews behavior, provenance, compatibility, and passing checks
   before merging. The maintainer resolves disagreements after considering
   feedback and records the reason for the decision.

The maintainer aims to triage the queue weekly, subject to availability.
Triage can identify a next step or reviewer before the change is ready for
approval. If you step away from an assignment, leave a comment with any
remaining work so someone else can pick it up. Reports can stay open while
they await a reviewer or implementer.

## Where to participate

Use [Q&A](https://github.com/docchrono/docchrono/discussions/categories/q-a) for help,
[Ideas](https://github.com/docchrono/docchrono/discussions/categories/ideas) for design,
[General](https://github.com/docchrono/docchrono/discussions/categories/general) for coordination
and [Show and tell](https://github.com/docchrono/docchrono/discussions/categories/show-and-tell)
for shareable examples. Summarize decisions on the relevant issue. Keep private documents out
of every public channel.

Mark an issue `ready` only after someone agrees to review it. Include a reproduction,
file pointers, a test command and acceptance criteria. Reserve `good first issue` for a
bounded change. Use `needs-design` while the behavior remains undecided. Explain delays,
offer a handoff on inactive work and leave unresolved reports open.

Ask before naming people in release notes or case studies. Recognize reproduction,
annotation, review, writing and accessibility work alongside implementation. Periodically
check time to a first test and substantive review, open review load, return contributions
and areas with a second reviewer. Count dependency updates separately.

## Roles and handoff

Contributors who repeatedly provide accurate reproductions or reviews can
volunteer for a defined review area. The maintainer can invite a reviewer
who shows sustained judgment and interest to take on maintenance. Record
the role and area in [MAINTAINERS.md](MAINTAINERS.md) after the person agrees.

If a maintainer steps down or becomes unavailable, a repository administrator
can appoint a willing successor. Record the new responsibilities and
reporting contacts, transfer release and repository access, and remove access
the outgoing maintainer no longer needs.
