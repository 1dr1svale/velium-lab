---
description: Rebuilds a decompiled function or module into compilable source, then verifies against the original
agent: reverse
---
Rebuild `$ARGUMENTS` (binary, then function or address).

Load the `matching-recompilation` skill. Delegate to the `rebuild` subagent with a precise brief: source file, address, exported pseudocode, known structures (see `Projects/<name>/NOTES.md`), and the goal — functional equivalence by default, matching if requested.

Return: the source in `Projects/<name>/src/`, the compile command, and the measured result of the comparison (not an impression).