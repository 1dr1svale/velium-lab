---
description: Test a kernel driver in the KLab VM (sign + full cycle + diagnosis)
---
Test the kernel driver: $ARGUMENTS

Process (follow AGENTS.md):
1. `lab_vm action=doctor`: stop and explain if `ready` is false.
2. If the .sys is not test-signed, sign it: `./lab sign <path.sys>`.
3. Run `lab_cycle` (with the test script if one was given or exists next to the driver).
4. Report the verdict. If `crashed` or `hang`: explain the bugcheck, the faulting function, the likely
   source line, and propose a concrete fix in the code.
5. If `pass`: rerun once with `verifier=true` and report.
Short final summary: verdict(s), cause, fix, runDir path.
