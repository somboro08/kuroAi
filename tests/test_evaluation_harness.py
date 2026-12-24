import runpy
from pathlib import Path


def test_evaluation_harness_is_valid_python_and_reports_cache_metrics():
    source = Path("scripts/evaluate_models.py").read_text(encoding="utf-8")
    namespace = runpy.run_path("scripts/evaluate_models.py")
    summarize = namespace["summarize"]
    summary = summarize([
        {"model": "gpt-5", "success": True, "expected_match": True, "json_valid": True, "tool_match": True, "latency_ms": 100, "input_tokens": 10, "output_tokens": 5, "estimated_cost_fcfa": 0.1, "cache_hit": False, "http_status": 200},
        {"model": "gpt-5", "success": True, "expected_match": True, "json_valid": True, "tool_match": True, "latency_ms": 10, "input_tokens": 10, "output_tokens": 5, "estimated_cost_fcfa": 0, "cache_hit": True, "http_status": 200},
    ])
    assert "def main" in source
    assert summary["gpt-5"]["cache_hits"] == 1
    assert summary["gpt-5"]["cache_hit_rate"] == 0.5
    assert summary["gpt-5"]["task_success_rate"] == 1.0
    assert summary["gpt-5"]["cost_per_successful_task_fcfa"] == 0.05
    assert summary["gpt-5"]["latency_p50_ms"] == 10
