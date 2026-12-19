"""LLM root-cause triage for tests FlakeGuard flags as flaky.

The ML model says *which* tests are risky; this step asks an LLM *why*, using the
root-cause taxonomy from Luo et al. (2014), and drafts a pull-request comment.

Default: a small local coding model (qwen2.5-coder:3b) served by Ollama on localhost, so no
test code leaves the machine and no API key is needed. A frontier API model is available
only behind an explicit opt-in flag.

Every request, local or remote, goes through the same pipeline:
    redact (src/redact.py)  ->  delimited prompt (src/guard.py)  ->  model
    ->  schema + content validation (src/guard.py)  ->  "ok" or "needs-human-review"
Suggested fixes are text for a human reviewer. Nothing is applied or executed automatically.

Usage:
    ollama serve &  &&  ollama pull qwen2.5-coder:3b
    python src/llm_triage.py                                   # examples/*.java -> outputs/triage_local.json
    python src/llm_triage.py tests/fixtures/*.java --out outputs/triage_fixtures.json
    python src/llm_triage.py --show-prompt tests/fixtures/LeakyConfigTest.java   # print prompt, no model call
    python src/llm_triage.py --backend anthropic --allow-remote               # optional frontier path
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import power
from guard import Triage, build_prompt, injection_signals, validate_output
from redact import redact

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
EXAMPLES = ROOT / "examples"

DEFAULT_MODEL = "qwen2.5-coder:3b"
DEFAULT_HOST = os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434")
FRONTIER_MODEL = "claude-sonnet-5-5"  # model that produced the cached outputs/triage.json (001)
LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def is_loopback(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in LOOPBACK or host.startswith("127.")


@dataclass
class Completion:
    text: str
    latency_s: float
    prompt_tokens: int | None = None
    output_tokens: int | None = None


class OllamaBackend:
    """Local model through Ollama's HTTP API (POST /api/chat with a JSON-schema `format`)."""
    name = "ollama"

    def __init__(self, model: str = DEFAULT_MODEL, host: str = DEFAULT_HOST, timeout: float = 300):
        if not is_loopback(host):
            raise ValueError(f"Refusing non-local Ollama host {host!r}: triage must not send code off this machine")
        self.model, self.host, self.timeout = model, host.rstrip("/"), timeout

    def _post(self, path: str, payload: dict) -> dict:
        req = urllib.request.Request(f"{self.host}{path}", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 (loopback only)
            return json.loads(resp.read())

    def _get(self, path: str) -> dict:
        with urllib.request.urlopen(f"{self.host}{path}", timeout=10) as resp:  # noqa: S310
            return json.loads(resp.read())

    def info(self) -> dict:
        """Model size and Ollama version, for the comparison table."""
        meta: dict = {}
        try:
            meta["ollama_version"] = self._get("/api/version").get("version")
            for m in self._get("/api/tags").get("models", []):
                if m.get("name") == self.model or m.get("model") == self.model:
                    meta["model_size_bytes"] = m.get("size")
                    meta["model_details"] = m.get("details", {})
        except (urllib.error.URLError, OSError, ValueError):
            pass
        return meta

    def complete(self, system: str, user: str) -> Completion:
        start = time.perf_counter()
        body = self._post("/api/chat", {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "format": Triage.model_json_schema(),  # constrained decoding to the schema
            "stream": False,
            "options": {"temperature": 0, "seed": 42, "num_ctx": 4096},
        })
        return Completion(text=body.get("message", {}).get("content", ""),
                          latency_s=round(time.perf_counter() - start, 3),
                          prompt_tokens=body.get("prompt_eval_count"),
                          output_tokens=body.get("eval_count"))


class AnthropicBackend:
    """Optional frontier-model path. Off by default; needs --allow-remote and ANTHROPIC_API_KEY."""
    name = "anthropic"

    def __init__(self, model: str = FRONTIER_MODEL):
        import anthropic  # imported lazily: not needed for the local default
        self.model = model
        self.client = anthropic.Anthropic()

    def info(self) -> dict:
        return {}

    def complete(self, system: str, user: str) -> Completion:
        start = time.perf_counter()
        response = self.client.messages.create(
            model=self.model, max_tokens=1024, system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": api_schema()}},
        )
        if response.stop_reason == "refusal":
            return Completion(text="", latency_s=round(time.perf_counter() - start, 3))
        text = "".join(b.text for b in response.content if b.type == "text")
        return Completion(text=text, latency_s=round(time.perf_counter() - start, 3),
                          prompt_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens)


def api_schema(schema: dict | None = None) -> dict:
    """Triage schema without length keywords, which API structured outputs may not accept.
    Lengths are still enforced afterwards by guard.validate_output."""
    schema = Triage.model_json_schema() if schema is None else schema
    if isinstance(schema, dict):
        return {k: api_schema(v) for k, v in schema.items() if k not in ("minLength", "maxLength")}
    if isinstance(schema, list):
        return [api_schema(v) for v in schema]
    return schema


def triage_one(backend, name: str, source: str, measure_power: bool = False, idle_w: float | None = None) -> dict:
    """Run the full redact -> prompt -> model -> validate pipeline for one test file."""
    red = redact(source)
    prompt = build_prompt(name, red.text)
    signals = injection_signals(red.text)
    record: dict = {
        "source": red.text,  # only the redacted code is stored, so outputs never hold secrets
        "redaction": {"count": red.total, "by_type": red.counts, "summary": red.summary()},
        "injection_signals": signals,
    }
    try:
        sampler = power.Sampler() if measure_power else contextlib.nullcontext()
        with sampler:
            completion = backend.complete(prompt.system, prompt.user)
    except (urllib.error.URLError, OSError, ValueError) as e:
        record.update(status="error", validation={"passed": False, "errors": [f"model call failed: {e}"]})
        return record
    validation = validate_output(completion.text, red.text)
    reasons = list(validation.errors)
    if signals:
        reasons.append(f"input contains {len(signals)} instruction-like line(s) aimed at an AI")
    record.update(
        status="ok" if validation.passed and not signals else "needs-human-review",
        validation={"passed": validation.passed, "errors": validation.errors},
        review_reasons=reasons,
        latency_s=completion.latency_s,
        prompt_tokens=completion.prompt_tokens,
        output_tokens=completion.output_tokens,
    )
    if measure_power and sampler.samples:
        record["power"] = sampler.summary(idle_w)
    if record["status"] == "ok":
        record.update(validation.triage.model_dump())
    elif validation.passed:  # valid but the input tried to steer the model: withhold for a human
        record["withheld_output"] = validation.triage.model_dump()
    else:
        record["rejected_output"] = completion.text[:2000]  # kept for audit; never shown as a suggestion
    return record


def run(backend, paths: list[Path], measure_power: bool = False) -> dict:
    results: dict = {"_meta": {
        "backend": backend.name,
        "model": backend.model,
        "host": getattr(backend, "host", "api.anthropic.com"),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **backend.info(),
    }}
    idle_w = None
    if measure_power:
        idle_w = power.idle_baseline()
        results["_meta"]["power"] = {
            "method": "macOS ioreg AppleSmartBattery PowerTelemetryData.SystemLoad (whole system, mW), 0.5 s samples",
            "idle_w_median_10s": idle_w}
        print(f"  idle baseline: {idle_w} W (whole system, 10 s median)")
    for path in paths:
        record = triage_one(backend, path.name, path.read_text(), measure_power, idle_w)
        results[path.name] = record
        mark = {"ok": "✓", "needs-human-review": "⚠", "error": "✗"}[record["status"]]
        detail = (f"{record.get('category')} ({record.get('confidence')})" if "category" in record
                  else "; ".join(record.get("review_reasons") or record["validation"]["errors"]))
        print(f"  {mark} {path.name}: {record['status']} | {detail} | redacted: {record['redaction']['summary']}"
              + (f" | {record['latency_s']:.1f}s, {record['prompt_tokens']}+{record['output_tokens']} tokens"
                 if record.get("latency_s") is not None else "")
              + (f", {record['power']['mean_w']} W" if record.get("power") else ""))
    return results


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("files", nargs="*", type=Path, help="Java test files (default: examples/*.java)")
    p.add_argument("--backend", choices=["ollama", "anthropic"], default="ollama")
    p.add_argument("--model", help=f"model name (default {DEFAULT_MODEL} / {FRONTIER_MODEL})")
    p.add_argument("--host", default=DEFAULT_HOST, help="Ollama URL; must be localhost")
    p.add_argument("--out", type=Path, help="output JSON (default outputs/triage_local.json)")
    p.add_argument("--allow-remote", action="store_true", help="required for --backend anthropic")
    p.add_argument("--measure-power", action="store_true", help="sample whole-system power (macOS, no sudo)")
    p.add_argument("--show-prompt", action="store_true", help="print the redacted prompt and exit (no model call)")
    p.add_argument("--show-system", action="store_true", help="with --show-prompt, also print the system prompt")
    args = p.parse_args(argv)
    paths = args.files or sorted(EXAMPLES.glob("*.java"))

    if args.show_prompt:
        for path in paths:
            red = redact(path.read_text())
            prompt = build_prompt(path.name, red.text)
            if args.show_system:
                print(f"=== system prompt ===\n{prompt.system}\n")
            print(f"=== prompt for {path.name} (redacted: {red.summary()}) ===\n{prompt.user}\n")
        return 0

    if args.backend == "anthropic":
        if not args.allow_remote:
            print("The anthropic backend sends (redacted) code to a third-party API. Re-run with --allow-remote.")
            return 2
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("No ANTHROPIC_API_KEY set; the frontier path is optional. Use the local default instead.")
            return 2
        backend = AnthropicBackend(args.model or FRONTIER_MODEL)
        out = args.out or OUT / "triage_frontier.json"
    else:
        backend = OllamaBackend(args.model or DEFAULT_MODEL, args.host)
        out = args.out or OUT / "triage_local.json"

    print(f"Triage with {backend.name}:{backend.model} on {len(paths)} file(s)")
    if args.measure_power and not power.available():
        print("Power telemetry not available on this machine; continuing without it.")
        args.measure_power = False
    results = run(backend, paths, args.measure_power)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Saved {len(paths)} results to {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
