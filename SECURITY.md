# Security policy

Pheme is a defensive name checker and part of the Phylakes, Mathena Labs' open-source AI security tools. It reads public PyPI and npm metadata for names you point it at. It does not install packages, and it does not say that a maintainer did anything wrong.

Use it on projects you are allowed to audit. Do not use a finding, the corpus, or the examples as a reason to harass a publisher or to register a lookalike yourself.

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

## Reporting a vulnerability

Please report vulnerabilities privately through [GitHub security advisories](https://github.com/mathena-labs/pheme/security/advisories/new) for this repository.

Do not open a public issue that contains a live token, a webhook URL with a secret, or an accusation against a named maintainer.

What helps a report:

- Pheme version (`pheme --version`) and the command you ran
- The check id, if one fired when it should not have, or the dependency line if a real issue was missed
- Whether a webhook URL, a query-string token, or a registry publisher field appeared in terminal output, Markdown, JSON, SARIF, or a log

A missed name is a bug. Printing a secret, or wording that calls a publisher an attacker, is a vulnerability. Pheme's promise is that output describes the name, the registry, and the public counts, and that it does not carry maintainer identity or credentials.

## What Pheme will not do

- No package installs, and no "let me show you by publishing a lookalike"
- No private or authenticated registries in v0.1
- No maintainer names, emails, or account ids in reports
- No account and no model key required to check or to watch

The hosts a live run calls are listed in the README. A fixture run calls none of them.
