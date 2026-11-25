from app.observability.pricing import ModelPrice, price_for, span_cost

PRICES = [
    ModelPrice("deepseek-v4.1-flash", r"deepseek-v4\.1-flash", True, 0.3, 1.2, 0.006),
    ModelPrice(
        "deepseek-v4.1-flash-offpeak",
        r"deepseek-v4\.1-flash-offpeak$",
        True,
        0.15,
        0.6,
        0.003,
    ),
    ModelPrice("jev-1.14.0", r"jev-1\.14\.0", True, 0.042, 0.0, 0.0),
]


def test_price_for_prefers_exact_model():
    assert price_for("deepseek-v4.1-flash", PRICES).name == "deepseek-v4.1-flash"
    assert (
        price_for("deepseek-v4.1-flash-offpeak", PRICES).name
        == "deepseek-v4.1-flash-offpeak"
    )
    assert price_for("jev-1.14.0", PRICES).name == "jev-1.14.0"
    assert price_for("gpt-x", PRICES) is None


def test_span_cost_splits_cached_prompt_tokens():
    cost = span_cost(1_000_000, 400_000, 100_000, PRICES[0])
    assert round(cost, 6) == round(0.6 * 0.3 + 0.4 * 0.006 + 0.1 * 1.2, 6)
