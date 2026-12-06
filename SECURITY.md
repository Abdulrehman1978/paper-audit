# Security policy

## Reporting a vulnerability

Please report security problems **privately** through
[GitHub security advisories](https://github.com/xiaozehh/paper-audit/security/advisories/new).
Do not open a public issue.

Relevant problems include, for example:

- code execution triggered by a crafted PDF, YAML or JSON file;
- prompt injection in paper text that changes the tool's behaviour or leaks local data;
- leakage of API keys, case files or local paths into reports or logs;
- the local web UI being reachable from other machines.

We aim to acknowledge reports within 7 days.

## Scope notes

paper-audit processes untrusted documents. Paper text is always passed to language models inside
blocks marked as untrusted, and instructions found in papers are recorded as findings, never
followed. Configuration rules are evaluated by named functions, not by `eval`.
