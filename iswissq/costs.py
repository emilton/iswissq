"""Per-request standard list-price estimates, never an account invoice."""
from decimal import Decimal
import re

PRICING_DATE = "2026-12-04"
PRICING_URL = "https://developers.openai.com/api/docs/pricing#images"
SUPPORTED = re.compile(r"gpt-image-2(?:(?:\.[56]-(?:flare|sunburst))?(?:-\d{4}-\d{2}-\d{2})?)?$")


def no_api_cost(reason="Local processing"):
    return {"usd": 0, "status": "no_api_call", "reason": reason, "currency": "USD"}


def image_api_cost(model, usage):
    result = {"usd": None, "status": "unavailable", "currency": "USD", "model": model,
              "pricing_date": PRICING_DATE, "pricing_source": PRICING_URL}
    if isinstance(usage, dict):
        # Keep numeric provider usage even if its schema cannot yet be priced.
        # No image, prompt, response body or credentials belong in this record.
        def numeric(values, depth=0):
            return {str(k)[:80]: v if type(v) is int and v >= 0 else numeric(v, depth + 1)
                    for k, v in values.items() if type(v) is int and v >= 0 or isinstance(v, dict) and depth < 2}
        result["usage"] = numeric(usage)
    if not SUPPORTED.fullmatch(model) or not isinstance(usage, dict):
        return result
    details = usage.get("input_tokens_details", {})
    output = usage.get("output_tokens_details")
    if not isinstance(details, dict) or (output is not None and not isinstance(output, dict)):
        return result
    tokens = {"input_text": details.get("text_tokens"), "input_image": details.get("image_tokens"),
              "output_image": output.get("image_tokens") if output is not None else usage.get("output_tokens")}
    if any(type(value) is not int or value < 0 for value in tokens.values()):
        return result
    # This adapter uses raster Image API edits. Do not guess prices for other
    # token modalities or a cached-token split that the endpoint did not return.
    if sum((tokens["input_text"], tokens["input_image"])) != usage.get("input_tokens") or tokens["output_image"] != usage.get("output_tokens"):
        return result
    if details.get("cached_tokens", 0) or (output or {}).get("text_tokens", 0):
        return result
    rates = {"input_text": Decimal("5"), "input_image": Decimal("8"), "output_image": Decimal("30")}
    amount = sum(Decimal(tokens[k]) * rates[k] for k in rates) / Decimal(1_000_000)
    return {**result, "usd": float(amount), "status": "estimated", "tokens": tokens,
            "rates_per_million": {k: float(v) for k, v in rates.items()}}


def job_api_cost(job):
    if job.get("api_cost"):
        return job["api_cost"]
    result, settings = job.get("result") or {}, job.get("settings") or {}
    if job["kind"] in {"surface", "export", "test"} or (settings.get("style") == "original" and not settings.get("artwork_prompt")) or settings.get("engine") in {"offline", "local-ai"} or result.get("engine") == "example" or result.get("reused_artwork"):
        return no_api_cost("Cached artwork or local processing")
    return {"usd": None, "status": "unavailable", "currency": "USD"}
