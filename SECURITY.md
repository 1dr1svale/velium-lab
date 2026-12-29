# Security Policy

## Handling untrusted binaries
Velium performs **static analysis only** in its core engine: inspected files are parsed as data and never executed. External tools (debugger, emulator, symbolic execution) must only be run in isolated environments (e.g., the KLab VM in `VM/`) on systems you own or are authorized to test.

## Reporting a vulnerability
Open a private security advisory on GitHub (Security → Advisories) or contact the maintainer. Please include steps to reproduce and affected version/commit.

## Scope
Issues in scope: unsafe execution paths in Velium code, secret leakage in the repo, dependency integrity problems in Setup scripts. Out of scope: vulnerabilities in third-party tools Velium merely detects (report upstream).
