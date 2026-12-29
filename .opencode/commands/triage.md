---
description: Full static triage of a binary and choice of the analysis pipeline
agent: reverse
---
Run the triage of `$ARGUMENTS`.

1. Run `lab-triage $ARGUMENTS` and read the summary produced.
2. Conclude, with evidence: format and architecture, compiler / language, packed or not (entropy, imports, diec verdict), protections, libraries and notable capabilities.
3. Announce the pipeline to follow (native, .NET, Java/Android, unpacking first) and the first 3 concrete leads to dig into (specific functions, strings or imports).

Do not run the target.