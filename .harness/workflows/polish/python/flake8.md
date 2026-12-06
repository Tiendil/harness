Apply the following instructions to findings reported by the configured Flake8 checks, within the current task's authorized repair scope.

- `E800` — Remove genuinely dead commented-out code. Preserve useful documentation, examples, and fixture data.
- `CCR001` (cognitive complexity) and `CFQ002` (argument count) — Prefer a clear, behavior-preserving local fix. A narrow suppression for the reported code MAY be used only when the finding is understood and the complexity or argument count is justified by the current design. Report unresolved findings rather than suppressing them or undertaking unauthorized broad refactoring.
- `F821` — If the finding is explained by a missing import and the intended definition is known, add the correct import. Otherwise ask the developer; do not guess the intended definition.
- Security findings — Fix actual security issues. Use a narrow suppression only for an intentional, justified exception whose security implications are understood. Ask the developer when unclear.
- Print-output findings — Remove unintended output or use the project's existing output or diagnostic mechanism as appropriate. Preserve intended CLI output and test behavior.
