# Harness Tools Polish Workflow

```toml donna
kind = "donna.lib.workflow"
start_operation_id = "intro"
```

Check Python formatting, module boundaries, code conventions, types, spelling, and CLI help.
Run the harness tools tests.

## Introduction

```toml donna
id = "intro"
kind = "donna.lib.output"
fsm_mode = "start"
next_operation_id = "check_isort"
```

{{ donna.lib.include("@/.harness/workflows/polish/conventions.md") }}

## Check import formatting with isort

```toml donna
id = "check_isort"
kind = "donna.lib.run_script"
save_stdout_to = "isort_stdout"
save_stderr_to = "isort_stderr"
goto_on_success = "check_black"
goto_on_failure = "fix_isort"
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
```

```text
{{ donna.lib.task_variable("isort_stdout") }}
{{ donna.lib.task_variable("isort_stderr") }}
```

Fix the import formatting reported by isort, then rerun the checks.
{{ donna.lib.goto("check_isort") }}

## Check Python formatting with Black

```toml donna
id = "check_black"
kind = "donna.lib.run_script"
save_stdout_to = "black_stdout"
save_stderr_to = "black_stderr"
goto_on_success = "check_tach"
goto_on_failure = "fix_black"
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
```

```text
{{ donna.lib.task_variable("black_stdout") }}
{{ donna.lib.task_variable("black_stderr") }}
```

Fix the formatting reported by Black, then rerun the checks.
{{ donna.lib.goto("check_isort") }}

## Check module boundaries with Tach

```toml donna
id = "check_tach"
kind = "donna.lib.run_script"
save_stdout_to = "tach_stdout"
save_stderr_to = "tach_stderr"
goto_on_success = "check_autoflake"
goto_on_failure = "fix_tach"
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
```

```text
{{ donna.lib.task_variable("tach_stdout") }}
{{ donna.lib.task_variable("tach_stderr") }}
```

{{ donna.lib.include("@/.harness/workflows/polish/python/tach.md") }}

Follow the module boundaries in `specs/harness_tools/modules_and_roles.md`.
Once all findings are resolved, rerun the checks.
{{ donna.lib.goto("check_isort") }}

## Check unused imports and variables with autoflake

```toml donna
id = "check_autoflake"
kind = "donna.lib.run_script"
save_stdout_to = "autoflake_stdout"
save_stderr_to = "autoflake_stderr"
goto_on_success = "check_flake8"
goto_on_failure = "fix_autoflake"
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
```

```text
{{ donna.lib.task_variable("autoflake_stdout") }}
{{ donna.lib.task_variable("autoflake_stderr") }}
```

Fix the unused imports and variables reported by autoflake, then rerun the checks.
{{ donna.lib.goto("check_isort") }}

## Check Python conventions with Flake8

```toml donna
id = "check_flake8"
kind = "donna.lib.run_script"
save_stdout_to = "flake8_stdout"
save_stderr_to = "flake8_stderr"
goto_on_success = "check_pylint"
goto_on_failure = "fix_flake8"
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
```

```text
{{ donna.lib.task_variable("flake8_stdout") }}
{{ donna.lib.task_variable("flake8_stderr") }}
```

Fix the issues reported by Flake8, then rerun the checks.
{{ donna.lib.goto("check_isort") }}

{{ donna.lib.include("@/.harness/workflows/polish/python/flake8.md") }}

## Check Python conventions with Pylint

```toml donna
id = "check_pylint"
kind = "donna.lib.run_script"
save_stdout_to = "pylint_stdout"
save_stderr_to = "pylint_stderr"
goto_on_success = "check_mypy"
goto_on_failure = "fix_pylint"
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
```

```text
{{ donna.lib.task_variable("pylint_stdout") }}
{{ donna.lib.task_variable("pylint_stderr") }}
```

Fix the issues reported by Pylint, then rerun the checks.
{{ donna.lib.goto("check_isort") }}

## Check Python types with mypy

```toml donna
id = "check_mypy"
kind = "donna.lib.run_script"
save_stdout_to = "mypy_stdout"
save_stderr_to = "mypy_stderr"
goto_on_success = "check_spelling"
goto_on_failure = "fix_mypy"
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
```

```text
{{ donna.lib.task_variable("mypy_stdout") }}
{{ donna.lib.task_variable("mypy_stderr") }}
```

Fix the issues reported by mypy, then rerun the checks.
{{ donna.lib.goto("check_isort") }}

{{ donna.lib.include("@/.harness/workflows/polish/python/mypy.md") }}

## Check spelling with codespell

```toml donna
id = "check_spelling"
kind = "donna.lib.run_script"
save_stdout_to = "spelling_stdout"
save_stderr_to = "spelling_stderr"
goto_on_success = "check_cli_help"
goto_on_failure = "fix_spelling"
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
```

```text
{{ donna.lib.task_variable("spelling_stdout") }}
{{ donna.lib.task_variable("spelling_stderr") }}
```

Fix the spelling issues reported by codespell, then rerun the checks.
{{ donna.lib.goto("check_isort") }}

## Check CLI help

```toml donna
id = "check_cli_help"
kind = "donna.lib.run_script"
save_stdout_to = "cli_help_stdout"
save_stderr_to = "cli_help_stderr"
goto_on_success = "run_tests"
goto_on_failure = "fix_cli_help"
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
```

```text
{{ donna.lib.task_variable("cli_help_stdout") }}
{{ donna.lib.task_variable("cli_help_stderr") }}
```

Fix the CLI help failure reported above, then rerun the checks.
{{ donna.lib.goto("check_isort") }}

## Run harness tools tests

```toml donna
id = "run_tests"
kind = "donna.lib.run_script"
save_stdout_to = "tests_stdout"
save_stderr_to = "tests_stderr"
goto_on_success = "finish"
goto_on_failure = "fix_tests"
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
```

```text
{{ donna.lib.task_variable("tests_stdout") }}
{{ donna.lib.task_variable("tests_stderr") }}
```

Fix the test failure reported above, then rerun the checks.
{{ donna.lib.goto("check_isort") }}

## Finish

```toml donna
id = "finish"
kind = "donna.lib.finish"
```

Harness Tools Polish workflow completed.
