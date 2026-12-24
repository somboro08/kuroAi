#!/usr/bin/env python3
"""Run a repeatable quality, latency and token benchmark against KuroAI."""
import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import httpx


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100) * (len(ordered) - 1))))
    return ordered[index]


def run_case(client: httpx.Client, base_url: str, api_key: str, project_id: str, model: str, case: dict, rates: tuple[float, float]) -> dict:
    payload = {
        "model": model,
        "messages": case["messages"],
        "project_id": project_id,
        "temperature": 0,
        "max_tokens": case.get("max_tokens", 1024),
    }
    for field in ("tools", "tool_choice", "cache"):
        if field in case:
            payload[field] = case[field]

    started = time.perf_counter()
    try:
        response = client.post(
            f"{base_url.rstrip('/')}/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
        latency_ms = (time.perf_counter() - started) * 1000
        body = response.json() if response.content else {}
        success = response.is_success
        message = (((body.get("choices") or [{}])[0].get("message")) or {})
        text = message.get("content") or ""
        tool_calls = message.get("tool_calls") or []
        usage = body.get("usage") or {}
        input_tokens = int(usage.get("prompt_tokens") or 0)
        output_tokens = int(usage.get("completion_tokens") or 0)
        expected = case.get("expected_contains")
        expected_match = expected is None or expected.casefold() in text.casefold()
        json_valid = True
        if case.get("expect_json"):
            try:
                json.loads(text)
            except (ValueError, TypeError):
                json_valid = False
        expected_tool_calls = bool(case.get("expect_tool_calls"))
        tool_match = bool(tool_calls) if expected_tool_calls else True
        input_rate, output_rate = rates
        estimated_cost = (input_tokens * input_rate + output_tokens * output_rate) / 1_000_000
        return {
            "case_id": case.get("id", "unnamed"),
            "category": case.get("category", "general"),
            "model": model,
            "http_status": response.status_code,
            "success": success,
            "expected_match": expected_match,
            "json_valid": json_valid,
            "tool_match": tool_match,
            "latency_ms": round(latency_ms, 2),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_cost_fcfa": round(estimated_cost, 8),
            "cache_hit": bool(usage.get("cache_hit", False)),
            "error": body.get("detail") or body.get("error", {}).get("message") if not success else None,
        }
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "case_id": case.get("id", "unnamed"),
            "category": case.get("category", "general"),
            "model": model,
            "http_status": 0,
            "success": False,
            "expected_match": False,
            "json_valid": False,
            "tool_match": False,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "input_tokens": 0,
            "output_tokens": 0,
            "estimated_cost_fcfa": 0,
            "cache_hit": False,
            "error": type(exc).__name__,
        }


def summarize(results: list[dict]) -> dict:
    groups = defaultdict(list)
    for result in results:
        groups[result["model"]].append(result)
    output = {}
    for model, rows in groups.items():
        latencies = [row["latency_ms"] for row in rows]
        successes = [row for row in rows if row["success"]]
        successful_tasks = [row for row in successes if row["expected_match"] and row["json_valid"] and row["tool_match"]]
        total_cost = sum(row["estimated_cost_fcfa"] for row in rows)
        output[model] = {
            "requests": len(rows),
            "success_rate": round(len(successes) / len(rows), 4),
            "expected_match_rate": round(sum(row["expected_match"] for row in successes) / max(1, len(successes)), 4),
            "json_valid_rate": round(sum(row["json_valid"] for row in successes) / max(1, len(successes)), 4),
            "tool_match_rate": round(sum(row["tool_match"] for row in successes) / max(1, len(successes)), 4),
            "latency_p50_ms": round(percentile(latencies, 50), 2),
            "latency_p95_ms": round(percentile(latencies, 95), 2),
            "input_tokens": sum(row["input_tokens"] for row in rows),
            "output_tokens": sum(row["output_tokens"] for row in rows),
            "estimated_cost_fcfa": round(total_cost, 8),
            "task_success_rate": round(len(successful_tasks) / len(rows), 4),
            "cost_per_successful_task_fcfa": round(total_cost / len(successful_tasks), 8) if successful_tasks else None,
            "cache_hits": sum(row["cache_hit"] for row in rows),
            "cache_hit_rate": round(sum(row["cache_hit"] for row in rows) / len(rows), 4),
            "error_statuses": dict(Counter(str(row["http_status"]) for row in rows if not row["success"])),
        }
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--models", required=True, help="Comma-separated model slugs or auto")
    parser.add_argument("--input-rate", type=float, default=0, help="FCFA per million input tokens; provide your configured rate to estimate cost")
    parser.add_argument("--output-rate", type=float, default=0, help="FCFA per million output tokens; provide your configured rate to estimate cost")
    parser.add_argument("--output", default="benchmark-report.json")
    args = parser.parse_args()

    cases = [json.loads(line) for line in Path(args.dataset).read_text(encoding="utf-8").splitlines() if line.strip()]
    models = [item.strip() for item in args.models.split(",") if item.strip()]
    results = []
    with httpx.Client(timeout=180) as client:
        for model in models:
            for case in cases:
                result = run_case(client, args.base_url, args.api_key, args.project_id, model, case, (args.input_rate, args.output_rate))
                results.append(result)
                print(f"{model} | {result['case_id']} | HTTP {result['http_status']} | {result['latency_ms']} ms")

    report = {"summary": summarize(results), "results": results}
    Path(args.output).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2, ensure_ascii=False))
    print(f"Report written to {args.output}")


if __name__ == "__main__":
    main()
