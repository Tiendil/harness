# Harness Tools Polish Workflow

```toml donna
kind = "donna.lib.workflow"
start = "check_isort()"
hints = ["intro"]
```

Check Python formatting, module boundaries, code conventions, types, spelling, and CLI help.
Run the harness tools tests.

## Repair conventions

```toml donna
id = "intro"
kind = "donna.lib.hint"
```

{{ donna.lib.include("@/.harness/workflows/polish/conventions.md") }}

## Check import formatting with isort

```toml donna
id = "check_isort"
kind = "donna.lib.run_script"
on_success = "check_black()"
on_failure = "fix_isort(check_stdout=stdout, check_stderr=stderr)"
```

```bash donna script
#!/usr/bin/env bash

set -e

mise run check:harness-tools:isort
```

## Fix isort issues

```toml donna
id = "fix_isort"
kind = "donna.lib.request_action"
vars.check_stdout.type = "string"
vars.check_stderr.type = "string"
contract.inputs = ["check_stdout", "check_stderr"]
```

```text
{{ donna.lib.task_variable("check_stdout") }}
{{ donna.lib.task_variable("check_stderr") }}
```

Fix the import formatting reported by isort, then choose the completion command for `{{ donna.lib.goto("check_isort") }}` to rerun the checks.

## Check Python formatting with Black

```toml donna
id = "check_black"
kind = "donna.lib.run_script"
on_success = "check_tach()"
on_failure = "fix_black(check_stdout=stdout, check_stderr=stderr)"
```

```bash donna script
#!/usr/bin/env bash

set -e

mise run check:harness-tools:black
```

## Fix Black issues

```toml donna
id = "fix_black"
kind = "donna.lib.request_action"
vars.check_stdout.type = "string"
vars.check_stderr.type = "string"
contract.inputs = ["check_stdout", "check_stderr"]
```

```text
{{ donna.lib.task_variable("check_stdout") }}
{{ donna.lib.task_variable("check_stderr") }}
```

Fix the formatting reported by Black, then choose the completion command for `{{ donna.lib.goto("check_isort") }}` to rerun the checks.

## Check module boundaries with Tach

```toml donna
id = "check_tach"
kind = "donna.lib.run_script"
on_success = "check_autoflake()"
on_failure = "fix_tach(check_stdout=stdout, check_stderr=stderr)"
```

```bash donna script
#!/usr/bin/env bash

set -e

mise run check:harness-tools:tach
```

## Fix Tach issues

```toml donna
id = "fix_tach"
kind = "donna.lib.request_action"
vars.check_stdout.type = "string"
vars.check_stderr.type = "string"
contract.inputs = ["check_stdout", "check_stderr"]
```

```text
{{ donna.lib.task_variable("check_stdout") }}
{{ donna.lib.task_variable("check_stderr") }}
```

{{ donna.lib.include("@/.harness/workflows/polish/python/tach.md") }}

After fixing the issues, choose the completion command for `{{ donna.lib.goto("check_isort") }}` to rerun the checks.

## Check unused imports and variables with autoflake

```toml donna
id = "check_autoflake"
kind = "donna.lib.run_script"
on_success = "check_flake8()"
on_failure = "fix_autoflake(check_stdout=stdout, check_stderr=stderr)"
```

```bash donna script
#!/usr/bin/env bash

set -e

mise run check:harness-tools:autoflake
```

## Fix autoflake issues

```toml donna
id = "fix_autoflake"
kind = "donna.lib.request_action"
vars.check_stdout.type = "string"
vars.check_stderr.type = "string"
contract.inputs = ["check_stdout", "check_stderr"]
```

```text
{{ donna.lib.task_variable("check_stdout") }}
{{ donna.lib.task_variable("check_stderr") }}
```

Fix the unused imports and variables reported by autoflake, then choose the completion command for `{{ donna.lib.goto("check_isort") }}` to rerun the checks.

## Check Python conventions with Flake8

```toml donna
id = "check_flake8"
kind = "donna.lib.run_script"
on_success = "check_pylint()"
on_failure = "fix_flake8(check_stdout=stdout, check_stderr=stderr)"
```

```bash donna script
#!/usr/bin/env bash

set -e

mise run check:harness-tools:flake8
```

## Fix Flake8 issues

```toml donna
id = "fix_flake8"
kind = "donna.lib.request_action"
vars.check_stdout.type = "string"
vars.check_stderr.type = "string"
contract.inputs = ["check_stdout", "check_stderr"]
```

```text
{{ donna.lib.task_variable("check_stdout") }}
{{ donna.lib.task_variable("check_stderr") }}
```

Fix the issues reported by Flake8, then choose the completion command for `{{ donna.lib.goto("check_isort") }}` to rerun the checks.

{{ donna.lib.include("@/.harness/workflows/polish/python/flake8.md") }}

## Check Python conventions with Pylint

```toml donna
id = "check_pylint"
kind = "donna.lib.run_script"
on_success = "check_mypy()"
on_failure = "fix_pylint(check_stdout=stdout, check_stderr=stderr)"
```

```bash donna script
#!/usr/bin/env bash

set -e

mise run check:harness-tools:pylint
```

## Fix Pylint issues

```toml donna
id = "fix_pylint"
kind = "donna.lib.request_action"
vars.check_stdout.type = "string"
vars.check_stderr.type = "string"
contract.inputs = ["check_stdout", "check_stderr"]
```

```text
{{ donna.lib.task_variable("check_stdout") }}
{{ donna.lib.task_variable("check_stderr") }}
```

Fix the issues reported by Pylint, then choose the completion command for `{{ donna.lib.goto("check_isort") }}` to rerun the checks.

## Check Python types with mypy

```toml donna
id = "check_mypy"
kind = "donna.lib.run_script"
on_success = "check_spelling()"
on_failure = "fix_mypy(check_stdout=stdout, check_stderr=stderr)"
```

```bash donna script
#!/usr/bin/env bash

set -e

mise run check:harness-tools:mypy
```

## Fix mypy issues

```toml donna
id = "fix_mypy"
kind = "donna.lib.request_action"
vars.check_stdout.type = "string"
vars.check_stderr.type = "string"
contract.inputs = ["check_stdout", "check_stderr"]
```

```text
{{ donna.lib.task_variable("check_stdout") }}
{{ donna.lib.task_variable("check_stderr") }}
```

Fix the issues reported by mypy, then choose the completion command for `{{ donna.lib.goto("check_isort") }}` to rerun the checks.

{{ donna.lib.include("@/.harness/workflows/polish/python/mypy.md") }}

## Check spelling with codespell

```toml donna
id = "check_spelling"
kind = "donna.lib.run_script"
on_success = "check_cli_help()"
on_failure = "fix_spelling(check_stdout=stdout, check_stderr=stderr)"
```

```bash donna script
#!/usr/bin/env bash

set -e

mise run check:harness-tools:spelling
```

## Fix spelling issues

```toml donna
id = "fix_spelling"
kind = "donna.lib.request_action"
vars.check_stdout.type = "string"
vars.check_stderr.type = "string"
contract.inputs = ["check_stdout", "check_stderr"]
```

```text
{{ donna.lib.task_variable("check_stdout") }}
{{ donna.lib.task_variable("check_stderr") }}
```

Fix the spelling issues reported by codespell, then choose the completion command for `{{ donna.lib.goto("check_isort") }}` to rerun the checks.

## Check CLI help

```toml donna
id = "check_cli_help"
kind = "donna.lib.run_script"
on_success = "run_tests()"
on_failure = "fix_cli_help(check_stdout=stdout, check_stderr=stderr)"
```

```bash donna script
#!/usr/bin/env bash

set -e

mise run check:harness-tools:cli:help
```

## Fix CLI help

```toml donna
id = "fix_cli_help"
kind = "donna.lib.request_action"
vars.check_stdout.type = "string"
vars.check_stderr.type = "string"
contract.inputs = ["check_stdout", "check_stderr"]
```

```text
{{ donna.lib.task_variable("check_stdout") }}
{{ donna.lib.task_variable("check_stderr") }}
```

Fix the CLI help failure reported above, then choose the completion command for `{{ donna.lib.goto("check_isort") }}` to rerun the checks.

## Run harness tools tests

```toml donna
id = "run_tests"
kind = "donna.lib.run_script"
on_success = "finish()"
on_failure = "fix_tests(check_stdout=stdout, check_stderr=stderr)"
```

```bash donna script
#!/usr/bin/env bash

set -e

mise run test:harness-tools
```

## Fix test failures

```toml donna
id = "fix_tests"
kind = "donna.lib.request_action"
vars.check_stdout.type = "string"
vars.check_stderr.type = "string"
contract.inputs = ["check_stdout", "check_stderr"]
```

```text
{{ donna.lib.task_variable("check_stdout") }}
{{ donna.lib.task_variable("check_stderr") }}
```

Fix the test failure reported above, then choose the completion command for `{{ donna.lib.goto("check_isort") }}` to rerun the checks.

## Finish

```toml donna
id = "finish"
kind = "donna.lib.finish"
```

Harness Tools Polish workflow completed.
