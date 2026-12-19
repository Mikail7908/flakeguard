"""LLM root-cause triage for tests FlakeGuard flags as flaky.

The ML model says *which* tests are risky; this step asks an LLM *why*, using the
root-cause taxonomy from Luo et al. (2014), and drafts a pull-request comment.

Results are cached to outputs/triage.json so the dashboard demo works offline.
Requires credentials: ANTHROPIC_API_KEY (or an `ant auth login` profile).
"""
import json
import sys
from typing import Literal

from pydantic import BaseModel, Field

from common import OUT, ROOT

MODEL = "claude-sonnet-5-5"
EXAMPLES = ROOT / "examples"

Category = Literal["async-wait", "concurrency", "test-order-dependency", "time", "network",
                   "resource-leak", "randomness", "io", "unknown"]


class Triage(BaseModel):
    category: Category = Field(description="Most likely root-cause category (Luo et al. 2014 taxonomy)")
    confidence: Literal["low", "medium", "high"]
    evidence: str = Field(description="The specific line(s) or pattern that indicate this cause, in one sentence")
    suggested_fix: str = Field(description="A concrete fix, in one or two sentences")
    pr_comment: str = Field(description="A friendly, concise GitHub PR review comment (max 60 words)")


SYSTEM = (
    "You are a senior test engineer helping a team triage flaky tests. A machine-learning model "
    "has flagged the test below as likely flaky. Identify the most probable root cause using the "
    "category list provided, cite the evidence in the code, and suggest a fix. If the code gives "
    "no clear signal, use 'unknown' with low confidence rather than guessing."
)


def triage(client, name: str, source: str) -> Triage | None:
    import anthropic
    try:
        response = client.messages.parse(
            model=MODEL,
            max_tokens=4000,
            system=SYSTEM,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": f"Test file `{name}`:\n\n```java\n{source}\n```"}],
            output_format=Triage,
        )
    except anthropic.APIStatusError as e:
        print(f"  ✗ {name}: API error {e.status_code}: {e.message}")
        return None
    except anthropic.APIConnectionError:
        print(f"  ✗ {name}: network error")
        return None
    if response.stop_reason == "refusal":
        print(f"  ✗ {name}: model declined")
        return None
    return response.parsed_output


def main() -> None:
    try:
        import anthropic
        client = anthropic.Anthropic()
    except Exception as e:  # missing credentials raise at construction or first call
        print(f"Skipping LLM triage (no Anthropic credentials): {e}")
        sys.exit(0)

    results = {}
    for path in sorted(EXAMPLES.glob("*.java")):
        source = path.read_text()
        try:
            result = triage(client, path.name, source)
        except TypeError as e:  # SDK raises this when no credentials can be resolved
            print(f"Skipping LLM triage (no Anthropic credentials found): {e}")
            sys.exit(0)
        if result:
            results[path.name] = {"source": source, **result.model_dump()}
            print(f"  ✓ {path.name}: {result.category} ({result.confidence}) - {result.evidence}")
    if results:
        (OUT / "triage.json").write_text(json.dumps(results, indent=2))
        print(f"Saved {len(results)} triage results to {OUT / 'triage.json'}")


if __name__ == "__main__":
    main()
