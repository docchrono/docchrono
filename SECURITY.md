# Security policy

[Report a vulnerability privately on GitHub](https://github.com/docchrono/docchrono/security/advisories/new).
Keep security details out of public issues, discussions, pull requests and example repositories.
If the form is unavailable, ask the maintainer at
[naveen.aifanatic@gmail.com](mailto:naveen.aifanatic@gmail.com) to arrange a private channel.
Send no sensitive attachments or exploit details in that initial email.

Include the affected version or commit, operating system, impact and the smallest synthetic
reproduction you can safely share. Remove credentials, confidential material, real identifiers
and local paths. The [maintainer](MAINTAINERS.md) will investigate privately and coordinate
disclosure. The usual weekly triage target does not guarantee a response or fix date.

## Which versions to report

DocChrono is alpha software. Security fixes target the latest PyPI release line, currently
0.1.0, and the development branch where affected. Reports on prereleases, adapters supplied
by this project and release infrastructure are welcome. Support for older builds is evaluated
case by case. See the [compatibility policy](docs/compatibility.md).

Examples include excessive resource use by parsers, unsafe case loading, broken provenance
checks, local file access beyond a selected case, cross-origin changes, active content in
reports and unintended disclosure of source material.

Review [local processing and export risks](docs/security-and-privacy.md) before handling
untrusted files. Keep the workbench on loopback. Treat every case and report as sensitive,
including files saved with `save_sanitized()`.
