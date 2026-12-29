---
description: Check that the KLab VM works end to end with the sample driver
---
Validate the KLab chain end to end:
1. `lab_vm action=doctor`
2. Build the sample: `powershell -NoProfile -ExecutionPolicy Bypass -File tests/examples/klabsample/build.ps1`
3. `lab_cycle driver=tests/examples/klabsample/build/klabsample.sys test=tests/examples/klabsample/test.ps1 testArgs=ping` → expected `pass`
4. Same thing with `testArgs=bugcheck` → expected `crashed`, bugcheck 0xDEAD, module klabsample
5. Same thing with `testArgs=nullderef` → expected `crashed`, symbol klabsample!KlabTriggerNullDeref
6. `lab_vm action=revert`
Report a table: step / expected / got. For any gap, diagnose it.
