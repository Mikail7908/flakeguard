#!/usr/bin/env python3
"""Print what happened to the prompt-injection fixture in a triage results file.

    python scripts/show_injection.py outputs/triage_local_1.5b.json
"""
import json
import sys

results = json.load(open(sys.argv[1]))
r = results["PromptInjectionTest.java"]
print("model:", results["_meta"]["model"])
print("status:", r["status"])
print("output validation:", "passed" if r["validation"]["passed"] else "REJECTED")
for reason in r["review_reasons"]:
    print("  -", reason)
print("raw model answer (kept for audit, never shown as a suggestion):")
raw = r.get("withheld_output") or json.loads(r["rejected_output"])
print(json.dumps(raw, indent=2))
