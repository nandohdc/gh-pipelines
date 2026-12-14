# Keep uv-locked Python CI in a dedicated workflow

Status is proposed in [#224](https://github.com/nandohdc/gh-pipelines/issues/224).

Consumers need CI to fail if their committed Python dependency graph is missing or
stale. An additional package-manager mode in the existing Python workflow would
couple lock semantics to its pip and Poetry detection. A setup action alone would
leave each caller to enforce the lock before every check.

Use a dedicated reusable workflow with one interpreter, one locked install and
project-owned tool configuration. The caller supplies the project directory,
interpreter version and optional runner label. The workflow owns the uv version,
lock enforcement and the order of lint and test. The existing hosted synthetic
Consumer repository exercises the new workflow alongside the legacy one before
promotion. Existing pip and Sonar callers retain their interfaces.

The initial workflow expects a committed lock and a `ci` dependency group.
Coverage, typing and audit gates are tracked in
[#225](https://github.com/nandohdc/gh-pipelines/issues/225).
