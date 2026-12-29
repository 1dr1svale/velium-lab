---
description: Analyze the latest KLab VM crash (dump or live kd)
---
Analyze the latest crash in the KLab VM. $ARGUMENTS

1. `lab_kd action=status` (if the broker is running): if `targetState=broken-in`, run
   `lab_kd action=cmd command="!analyze -v"`, then `k`, `!thread`, then **`lab_kd action=go`**.
2. Otherwise `lab_crash action=check` then `lab_crash action=analyze`.
3. If the analysis is not enough, open `analysis.fullLog` and dig in (stack, parameters p1..p4 by bugcheck type).
4. Conclusion: bugcheck (name + meaning of the parameters), responsible module/function, root cause
   hypothesis, suggested fix, and how to confirm it (e.g. Driver Verifier, breakpoint).
