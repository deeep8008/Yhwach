"""Model pricing table and per-session USD cost tracker."""

from pydantic import BaseModel


class ModelPrice(BaseModel):
    """Price in USD per 1 million tokens."""

    input_per_million: float
    output_per_million: float


# Approximate OpenRouter rates (USD per 1M tokens) for session cost telemetry.
MODEL_PRICING: dict[str, ModelPrice] = {
    "deepseek/deepseek-chat": ModelPrice(input_per_million=0.27, output_per_million=1.10),
    "openai/gpt-4o-mini": ModelPrice(input_per_million=0.15, output_per_million=0.60),
    "anthropic/claude-3.5-sonnet": ModelPrice(input_per_million=3.00, output_per_million=15.00),
    "anthropic/claude-sonnet-4": ModelPrice(input_per_million=3.00, output_per_million=15.00),
    "google/gemini-4-hydrogen": ModelPrice(input_per_million=1.50, output_per_million=7.50),
    "google/gemini-4-carbon": ModelPrice(input_per_million=4.00, output_per_million=20.00),
}

DEFAULT_PAID_PRICE = ModelPrice(input_per_million=1.00, output_per_million=3.00)


def get_model_price(model: str) -> ModelPrice:
    """Return pricing for `model`; all `:free` OpenRouter models cost $0.00."""
    if model.endswith(":free"):
        return ModelPrice(input_per_million=0.0, output_per_million=0.0)
    return MODEL_PRICING.get(model, DEFAULT_PAID_PRICE)


def calculate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    """Compute USD cost for a single LLM call."""
    price = get_model_price(model)
    input_cost = (max(0, prompt_tokens) / 1_000_000) * price.input_per_million
    output_cost = (max(0, completion_tokens) / 1_000_000) * price.output_per_million
    return input_cost + output_cost


class CostTracker:
    """Accumulates token counts and dollar spend across an agent session."""

    def __init__(self) -> None:
        self.total_prompt_tokens: int = 0
        self.total_completion_tokens: int = 0
        self.total_cost_usd: float = 0.0
        self.calls_by_model: dict[str, int] = {}

    def record(self, model: str, prompt_tokens: int, completion_tokens: int) -> float:
        """Record one LLM call and return the cost added for this call."""
        call_cost = calculate_cost_usd(model, prompt_tokens, completion_tokens)
        self.total_prompt_tokens += max(0, prompt_tokens)
        self.total_completion_tokens += max(0, completion_tokens)
        self.total_cost_usd += call_cost
        self.calls_by_model[model] = self.calls_by_model.get(model, 0) + 1
        return call_cost
