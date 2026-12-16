"""89 — Agent Policy Gate: an incomplete action is INDETERMINATE until acknowledged.

When a declared input is absent and the policy does not explicitly handle the
absence, the gate returns ``status="indeterminate"`` (never a permit) with
``missing_inputs`` naming what is needed, ``unevaluable_rules`` showing which
rules could not evaluate, and ``posture_verdict`` showing what the default
posture would decide.

The caller (a person or an agent) may:
  - Supply the missing input(s) and retry (the gate evaluates fully).
  - Acknowledge the indeterminacy (``acknowledge_indeterminate=True``) and
    proceed with the default posture's verdict.

This example demonstrates both paths on a temperature-threshold gate.

Usage:
    python 89_indeterminate_acknowledge.py
"""

from __future__ import annotations

import argparse

from ambertraceai import AmbertraceError

from _common import add_common_args, print_section, run_demo

POLICY_TEXT = (
    "Deny actions where temperature_c exceeds 40. "
    "Otherwise permit by default."
)

DECISION_TABLE = {
    "mode": "ladder",
    "rows": [
        {"label": "deny", "order": 2, "permits": False},
        {"label": "approve", "order": 1, "default": True, "permits": True},
    ],
}


def _show(verdict: dict) -> None:
    print(f"    status:             {verdict.get('status')}")
    print(f"    decision:           {verdict.get('decision')}")
    print(f"    permitted:          {verdict.get('permitted')}")
    if verdict.get("missing_inputs"):
        print(f"    missing_inputs:     {verdict.get('missing_inputs')}")
    if verdict.get("unevaluable_rules"):
        print(f"    unevaluable_rules:  {verdict.get('unevaluable_rules')}")
    if verdict.get("posture_verdict"):
        print(f"    posture_verdict:    {verdict.get('posture_verdict')}")


def run_indeterminate_demo(api, args: argparse.Namespace) -> None:
    print_section(1, 5, "Authoring a default-allow gate")
    try:
        result = api.agent_policy.author(POLICY_TEXT, decision_table=DECISION_TABLE)
    except AmbertraceError as exc:
        if getattr(exc, "status_code", None) == 404:
            print("  The Agent Policy Gate is not enabled on this deployment "
                  "(preview capability) — skipping.")
            return
        raise
    pid = result["platform"]["id"]
    print(f"  Authored verified policy -> platform {pid}")

    print_section(2, 5, "An action MISSING temperature_c is indeterminate")
    v = api.agent_policy.authorize_action(
        pid, tool="operate", args={"region": "north"})
    _show(v)
    assert v["status"] == "indeterminate", f"expected indeterminate, got {v['status']}"
    assert v["permitted"] is False

    print_section(3, 5, "Acknowledge and proceed with the default posture")
    v2 = api.agent_policy.authorize_action(
        pid, tool="operate", args={"region": "north"},
        acknowledge_indeterminate=True)
    _show(v2)
    assert v2["status"] == "decided"
    assert v2["permitted"] is True

    print_section(4, 5, "Supply the missing input (no acknowledge needed)")
    v3 = api.agent_policy.authorize_action(
        pid, tool="operate", args={"region": "north", "temperature_c": 25})
    _show(v3)
    assert v3["status"] == "decided"
    assert v3["permitted"] is True

    print_section(5, 5, "Supply a violating value")
    v4 = api.agent_policy.authorize_action(
        pid, tool="operate", args={"region": "north", "temperature_c": 50})
    _show(v4)
    assert v4["status"] == "decided"
    assert v4["permitted"] is False


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add_common_args(parser)
    args = parser.parse_args()
    run_demo(run_indeterminate_demo, args)


if __name__ == "__main__":
    main()
