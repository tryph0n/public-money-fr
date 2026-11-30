# Security policy

## Report a vulnerability

Report a vulnerability in private, with GitHub private vulnerability reporting:
<https://github.com/tryph0n/public-money-fr/security/advisories/new>

Do not open a public issue for it. The issue tracker is public, and a report of a leaked token
or of a flaw in the application must not be public before a fix.

## What this covers

- The code of the repository, including the package `core`.
- The workflows in `.github/workflows/` and the token that they use to publish datasets.
- The application in `app/`.

An error in the data (a wrong value, a wrong source) is not a secret and other people can check
it. Open a public issue with the "Data error" form instead.

## Supported version

Only `main`. The project has no release yet. No response time is promised.
