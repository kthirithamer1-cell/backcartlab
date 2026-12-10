"""Unit tests for AI Loyalty Budget Wizard and anti-fraud points guards."""

from apps.loyalty.wizard import compute_loyalty_wizard_plan


def test_loyalty_wizard_computes_ascending_tiers_within_budget():
    plan = compute_loyalty_wizard_plan(
        niche="salon",
        average_ticket_dt=40.0,
        budget_pct=7,
        mode="points",
    )
    assert plan["niche"] == "salon"
    assert plan["points_per_purchase"] >= 5
    assert plan["points_per_visit"] >= 5
    assert plan["points_per_referral"] >= 15
    assert len(plan["tiers"]) == 3
    costs = [t["points_cost"] for t in plan["tiers"]]
    assert costs == sorted(costs)
    assert all(c >= 50 for c in costs)


def test_loyalty_wizard_clamps_extreme_inputs_and_handles_stamps():
    plan = compute_loyalty_wizard_plan(
        niche="unknown_niche",
        average_ticket_dt=0.5,
        budget_pct=99,
        mode="stamps",
    )
    assert plan["niche"] == "general"
    assert plan["average_ticket_dt"] == 2.0
    assert plan["budget_pct"] == 15
    assert plan["mode"] == "stamps"
    assert 5 <= plan["stamps_required"] <= 12
