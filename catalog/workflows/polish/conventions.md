Polish repairs MUST be limited to fixing findings from the configured checks.
Repairs MUST preserve intended behavior and comply with applicable specifications.
Polishing does not itself authorize new behavior, architectural restructuring, or unrelated refactoring.
Ask the developer before making a repair that requires such a change or an unresolved domain decision unless already authorized.

Fixes SHOULD address the cause of a finding before adding a suppression.
Suppressions MUST represent understood and justified exceptions and use the smallest practical scope.
Checker configuration and tests MUST NOT be weakened merely to hide findings.

Mechanical cleanup MUST preserve required dynamic behavior, intentional public re-exports, and initialization side effects.
Before removing apparently unused code or accepting automated removal, check whether it serves those roles.
Imports retained for side effects SHOULD make their purpose explicit enough to survive cleanup.
