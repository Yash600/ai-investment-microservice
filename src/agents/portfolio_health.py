import yfinance as yf
from datetime import datetime
from src.models.schemas import (
    UserProfile,
    PortfolioHealthResponse,
    ConcentrationRisk,
    Performance,
    BenchmarkComparison,
    Observation,
    Position,
)

# ---------------------------------------------------------------------------
# Disclaimer — required on every response
# ---------------------------------------------------------------------------
DISCLAIMER = (
    "This is not investment advice. The information provided is for informational "
    "purposes only and should not be construed as financial, legal, or tax advice. "
    "Past performance is not indicative of future results. Please consult a qualified "
    "financial advisor before making any investment decisions."
)

# ---------------------------------------------------------------------------
# Benchmark ticker mapping
# ---------------------------------------------------------------------------
BENCHMARK_MAP = {
    "S&P 500": "^GSPC",
    "QQQ": "QQQ",
    "MSCI World": "URTH",
    "FTSE 100": "^FTSE",
    "NIKKEI 225": "^N225",
}


def _get_current_price(ticker: str) -> float | None:
    """Fetch current price for a ticker using yfinance. Returns None on failure."""
    try:
        data = yf.Ticker(ticker)
        price = data.fast_info.last_price
        return float(price) if price else None
    except Exception:
        return None


def _get_benchmark_return(benchmark: str) -> float | None:
    """Fetch 1-year return for the benchmark index. Returns None on failure."""
    try:
        ticker = BENCHMARK_MAP.get(benchmark, "^GSPC")
        data = yf.Ticker(ticker)
        hist = data.history(period="1y")
        if hist.empty:
            return None
        start_price = hist["Close"].iloc[0]
        end_price = hist["Close"].iloc[-1]
        return round((end_price - start_price) / start_price * 100, 2)
    except Exception:
        return None


def _calculate_concentration(
    positions: list[Position],
    current_prices: dict[str, float],
) -> ConcentrationRisk:
    """Calculate concentration risk metrics."""
    values = []
    for pos in positions:
        price = current_prices.get(pos.ticker)
        if price:
            values.append((pos.ticker, pos.quantity * price))

    if not values:
        return ConcentrationRisk(
            top_position_pct=0.0,
            top_3_positions_pct=0.0,
            flag="low",
        )

    total = sum(v for _, v in values)
    sorted_values = sorted(values, key=lambda x: x[1], reverse=True)

    top1_pct = round(sorted_values[0][1] / total * 100, 2) if len(sorted_values) >= 1 else 0.0
    top3_pct = round(sum(v for _, v in sorted_values[:3]) / total * 100, 2) if len(sorted_values) >= 3 else top1_pct

    if top1_pct >= 40:
        flag = "high"
    elif top1_pct >= 25:
        flag = "medium"
    else:
        flag = "low"

    return ConcentrationRisk(
        top_position_pct=top1_pct,
        top_3_positions_pct=top3_pct,
        flag=flag,
    )


def _calculate_performance(
    positions: list[Position],
    current_prices: dict[str, float],
) -> Performance:
    """Calculate total and annualized portfolio return."""
    total_cost = 0.0
    total_value = 0.0
    earliest_date = None

    for pos in positions:
        price = current_prices.get(pos.ticker)
        if price:
            cost = pos.quantity * pos.avg_cost
            value = pos.quantity * price
            total_cost += cost
            total_value += value

            purchased = datetime.strptime(pos.purchased_at, "%Y-%m-%d")
            if earliest_date is None or purchased < earliest_date:
                earliest_date = purchased

    if total_cost == 0:
        return Performance(total_return_pct=0.0, annualized_return_pct=0.0)

    total_return = round((total_value - total_cost) / total_cost * 100, 2)

    # Annualized return
    if earliest_date:
        years = (datetime.now() - earliest_date).days / 365.25
        if years > 0:
            annualized = round(((total_value / total_cost) ** (1 / years) - 1) * 100, 2)
        else:
            annualized = total_return
    else:
        annualized = total_return

    return Performance(
        total_return_pct=total_return,
        annualized_return_pct=annualized,
    )


def _build_observations(
    concentration: ConcentrationRisk,
    performance: Performance,
    benchmark: BenchmarkComparison,
    positions: list[Position],
    current_prices: dict[str, float],
    risk_profile: str,
) -> list[Observation]:
    """Generate plain English observations for the user."""
    observations = []

    # Concentration warning
    if concentration.flag == "high":
        top_pos = max(
            positions,
            key=lambda p: p.quantity * current_prices.get(p.ticker, 0)
        )
        observations.append(Observation(
            severity="warning",
            text=(
                f"{top_pos.ticker} makes up {concentration.top_position_pct}% of your portfolio. "
                f"This is highly concentrated — a single bad quarter could significantly hurt your returns."
            ),
        ))
    elif concentration.flag == "medium":
        observations.append(Observation(
            severity="info",
            text=f"Your top position is {concentration.top_position_pct}% of your portfolio. Consider diversifying further.",
        ))

    # Performance vs benchmark
    if benchmark.alpha_pct > 0:
        observations.append(Observation(
            severity="info",
            text=(
                f"You are outperforming {benchmark.benchmark} by {benchmark.alpha_pct}% — good result. "
                f"Keep monitoring to ensure this holds."
            ),
        ))
    else:
        observations.append(Observation(
            severity="warning",
            text=(
                f"You are underperforming {benchmark.benchmark} by {abs(benchmark.alpha_pct)}%. "
                f"Consider reviewing your allocation."
            ),
        ))

    # Risk profile mismatch
    if risk_profile == "conservative" and concentration.flag == "high":
        observations.append(Observation(
            severity="warning",
            text="Your concentration level is high for a conservative risk profile. Consider rebalancing.",
        ))

    return observations


def run(user: dict) -> dict:
    """
    Main entry point for the Portfolio Health agent.
    Accepts user dict, returns PortfolioHealthResponse as dict.
    Never crashes — handles empty portfolio gracefully.
    """
    # Parse user data
    profile = UserProfile(**user)
    benchmark_name = profile.preferences.get("preferred_benchmark", "S&P 500")

    # --- Handle empty portfolio ---
    if not profile.positions:
        return {
            "concentration_risk": ConcentrationRisk(
                top_position_pct=0.0,
                top_3_positions_pct=0.0,
                flag="low",
            ).model_dump(),
            "performance": Performance(
                total_return_pct=0.0,
                annualized_return_pct=0.0,
            ).model_dump(),
            "benchmark_comparison": BenchmarkComparison(
                benchmark=benchmark_name,
                portfolio_return_pct=0.0,
                benchmark_return_pct=0.0,
                alpha_pct=0.0,
            ).model_dump(),
            "observations": [
                Observation(
                    severity="info",
                    text=(
                        f"Welcome {profile.name}! Your account is verified and ready. "
                        f"You have no positions yet. Based on your {profile.risk_profile} risk profile, "
                        f"consider starting with a diversified index fund like VOO or VTI "
                        f"before adding individual stocks."
                    ),
                ).model_dump()
            ],
            "disclaimer": DISCLAIMER,
        }

    # --- Fetch current prices for all positions ---
    current_prices = {}
    for pos in profile.positions:
        price = _get_current_price(pos.ticker)
        if price:
            current_prices[pos.ticker] = price

    # --- Calculate metrics ---
    concentration = _calculate_concentration(profile.positions, current_prices)
    performance = _calculate_performance(profile.positions, current_prices)

    # --- Benchmark comparison ---
    benchmark_return = _get_benchmark_return(benchmark_name) or 0.0
    alpha = round(performance.total_return_pct - benchmark_return, 2)
    benchmark = BenchmarkComparison(
        benchmark=benchmark_name,
        portfolio_return_pct=performance.total_return_pct,
        benchmark_return_pct=benchmark_return,
        alpha_pct=alpha,
    )

    # --- Build observations ---
    observations = _build_observations(
        concentration=concentration,
        performance=performance,
        benchmark=benchmark,
        positions=profile.positions,
        current_prices=current_prices,
        risk_profile=profile.risk_profile,
    )

    # --- Return structured response ---
    return PortfolioHealthResponse(
        concentration_risk=concentration,
        performance=performance,
        benchmark_comparison=benchmark,
        observations=observations,
        disclaimer=DISCLAIMER,
    ).model_dump()