"""90 — Best tier (auto): serve the forecast from the best-scoring tier.

By default ``symbolic_forecast`` serves the standard forecast. Pass
``approach="best"`` to serve whichever tier scores best on the config's
objective over the holdout. The response's ``served_tier`` names it and
``per_tier_skill`` (with ``include_fitted_series=True``) shows the scores
behind the choice.

    python 90_best_tier_forecast.py --platform-id 12 --config-id 3
"""

from __future__ import annotations

import argparse

from _common import add_common_args, print_section, run_demo


def run_best_tier(api, args: argparse.Namespace) -> None:
    total = 2
    pid, cid = args.platform_id, args.config_id

    print_section(1, total, "Default forecast")
    default = api.predictions.symbolic_forecast(
        pid, prediction_config_id=cid, include_fitted_series=True)
    print(f"  Served tier: {default['served_tier']}  "
          f"value={default['forecast']['value']:.4f}")

    print_section(2, total, "Best tier (auto): serve the highest-scoring tier")
    best = api.predictions.symbolic_forecast(
        pid, prediction_config_id=cid, include_fitted_series=True, approach="best")
    print(f"  Served tier: {best['served_tier']}  "
          f"value={best['forecast']['value']:.4f}  "
          f"{best['objective']}={best['objective_value']}")
    for tier, scores in best["per_tier_skill"].items():
        print(f"    {tier}: {scores}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Best tier (auto) -- serve the best-scoring forecast tier")
    add_common_args(parser)
    parser.add_argument("--platform-id", type=int, required=True,
                        help="Platform to forecast on")
    parser.add_argument("--config-id", type=int, required=True,
                        help="Prediction config id on that platform")
    args = parser.parse_args()
    run_demo(run_best_tier, args)


if __name__ == "__main__":
    main()
