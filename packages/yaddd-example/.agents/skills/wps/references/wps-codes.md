# WPS codes enabled in `.flake8`

Reference for the skill in `../SKILL.md`. `.flake8` is the source of truth: it
selects exactly the 30 **active** codes below, as emitted by
`wemake-python-styleguide` 1.9.1. The second table lists 27 **retired** codes
that WPS 1.x no longer produces; where applicable, the right-hand column names
the Ruff rule that took over. Keep them in mind while generating code even
though `flake8` will not flag them.

## Active WPS codes (30)

| Code | Rule | What to avoid |
|---|---|---|
| WPS116 | `ConsecutiveUnderscoresInNameViolation` | More than one consecutive underscore in names (outside dunders) |
| WPS119 | `UnicodeNameViolation` | Non-ASCII identifiers |
| WPS121 | `UnusedVariableIsUsedViolation` | Using a variable explicitly marked as unused |
| WPS123 | `WrongUnusedVariableNameViolation` | Unused variables named with multiple underscores |
| WPS308 | `ConstantCompareViolation` | Comparing two literals |
| WPS314 | `ConstantConditionViolation` | `if`/`match` whose condition is always truthy or falsy |
| WPS330 | `UselessOperatorsViolation` | Redundant unary or comparison operators |
| WPS344 | `ZeroDivisionViolation` | Explicit division or modulo by zero |
| WPS347 | `VagueImportViolation` | Ambiguous imported names such as `loads`, `dumps`, `to_*`, `from_*` |
| WPS357 | `LineCompriseCarriageReturnViolation` | `\r` line breaks |
| WPS402 | `OveruseOfNoqaCommentViolation` | Too many `# noqa` comments in one module |
| WPS411 | `EmptyModuleViolation` | Empty modules (delete or document them) |
| WPS418 | `BaseExceptionSubclassViolation` | Custom exceptions inheriting from `BaseException` |
| WPS426 | `LambdaInsideLoopViolation` | `lambda` inside a loop body |
| WPS427 | `UnreachableCodeViolation` | Statements that can never execute |
| WPS438 | `StopIterationInsideGeneratorViolation` | Raising `StopIteration` inside a generator |
| WPS448 | `IncorrectExceptOrderViolation` | `except` clauses ordered general before specific |
| WPS458 | `ImportCollisionViolation` | Importing from a module already imported in the same file |
| WPS463 | `GetterWithoutReturnViolation` | `get_*` functions without a return value |
| WPS500 | `UselessLoopElseViolation` | Loop `else` without `break` |
| WPS505 | `NestedTryViolation` | `try` block nested inside another `try` |
| WPS515 | `OpenWithoutContextManagerViolation` | `open()` without `with` |
| WPS516 | `TypeCompareViolation` | Comparing types with `type(obj) == ...` |
| WPS523 | `AlmostSwappedViolation` | Non-idiomatic variable swap |
| WPS524 | `MisrefactoredAssignmentViolation` | Misrefactored self-assignment |
| WPS533 | `DuplicateIfConditionViolation` | Repeated condition in `if`/`elif` branches |
| WPS534 | `UselessTernaryViolation` | Ternary expression that always yields the same value |
| WPS606 | `WrongBaseClassViolation` | Non-class expression used as a base class |
| WPS608 | `WrongSuperCallViolation` | `super()` with arguments or outside a method |
| WPS616 | `BuggySuperContextViolation` | `super()` called in an invalid context |

## Retired WPS codes (27)

| Code | Original rule | Ruff replacement (if any) |
|---|---|---|
| WPS113 | Same alias in import (`import x as x`) | `PLC0414` |
| WPS125 | Builtin shadowing | `A001` |
| WPS306 | Explicit `object` base class | — |
| WPS312 | Comparison of a variable to itself | `PLR0124` |
| WPS323 | `%` string formatting | `UP031` |
| WPS326 | Implicit string concatenation | `ISC001` |
| WPS329 | Useless `except` case | `TRY203` |
| WPS415 | Duplicate exception in `except` clauses | `B025` |
| WPS416 | `yield` inside comprehension | — |
| WPS417 | Duplicate item in a hash/set literal | `B033` |
| WPS423 | `raise NotImplemented` | `F901` |
| WPS424 | Catching `BaseException` | `BLE001` |
| WPS428 | Statement with no effect | `B015` |
| WPS433 | Import nested in a function | `PLC0415` |
| WPS434 | Assigning a variable to itself | `PLW0127` |
| WPS452 | `break`/`continue` in `finally` | `B012` |
| WPS454 | Raising `Exception` or `BaseException` | `TRY003` (partial) |
| WPS467 | Bare `raise` outside `except` | `PLE0704` |
| WPS502 | Simplifiable `if` condition | `SIM108` |
| WPS503 | Useless `else` after `return` | `RET505` |
| WPS507 | Unpythonic `len()` comparison with zero | `PLC1802` |
| WPS511 | Separate `isinstance` calls on one variable | `SIM101` |
| WPS512 | `isinstance` with a single-element tuple | `UP038` |
| WPS521 | `is` comparison with a constant | `F632` |
| WPS526 | `yield` in `for` instead of `yield from` | `UP028` |
| WPS531 | `if` that simply returns a boolean | `RET505` |
| WPS609 | Direct magic attribute/method call | `PLC2801` |

Ruff rule families enabled in `pyproject.toml` (`A`, `SIM`, `ISC`, `RET`,
`PIE`, `PL`, `RUF`) cover most of these retired rules in practice; others are
covered by the always-on `F`, `B`, `UP` families or deliberately left out (see
`[tool.ruff.lint].ignore` and core DDD rules). `PLC0415` (nested imports,
formerly WPS433) is preview-only in current Ruff releases, so that rule stays a
design guideline enforced in review rather than by the gate.
