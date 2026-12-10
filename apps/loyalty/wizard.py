"""
AI-assisted Loyalty Budget Wizard (Groq -> OpenRouter -> Gemini + deterministic fallback).

The AI estimates realistic Tunisian reward costs in DT for the chosen niche & ticket size,
while deterministic Python math computes `points_per_visit`, `points_per_purchase`,
and each reward's `points_cost` so total reward cost stays within the owner's target budget %.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Any

from django.core.cache import cache

NICHE_FALLBACK_REWARDS: dict[str, list[tuple[str, float]]] = {
    "salon": [
        ("Soin capillaire offert", 0.45),
        ("Brushing ou coupe -25%", 0.85),
        ("Coupe + Brushing VIP offert", 1.5),
    ],
    "boutique": [
        ("Bon d'achat 10 DT", 0.35),
        ("Bon d'achat 25 DT", 0.8),
        ("Article surprise VIP offert", 1.4),
    ],
    "fitness": [
        ("Boisson protéinée offerte", 0.25),
        ("1 séance coaching privé", 0.8),
        ("1 semaine d'abonnement offerte", 1.5),
    ],
    "auto": [
        ("Nettoyage intérieur offert", 0.4),
        ("Lavage complet VIP offert", 0.9),
        ("Lustrage carrosserie -30%", 1.6),
    ],
    "wellness": [
        ("Accès Hammam / Sauna offert", 0.45),
        ("Massage relaxant 30 min", 1.0),
        ("Rituel Spa complet VIP", 1.8),
    ],
    "cafe": [
        ("Café ou boisson offerte", 0.3),
        ("Pâtisserie maison au choix", 0.6),
        ("Brunch ou coffret gourmand", 1.4),
    ],
    "services": [
        ("Consultation prioritaire offerte", 0.4),
        ("-15% sur votre prochaine facture", 0.9),
        ("Prestation bonus VIP offerte", 1.6),
    ],
    "general": [
        ("Remise -10% immédiate", 0.35),
        ("Bon cadeau 20 DT", 0.85),
        ("Cadeau VIP exclusif", 1.5),
    ],
}

VALID_NICHES = set(NICHE_FALLBACK_REWARDS.keys())


def _extract_json_object(text: str) -> dict[str, Any] | None:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            try:
                obj = json.loads(match.group(0))
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None
    return None


def _call_loyalty_ai(niche: str, ticket_dt: float) -> list[tuple[str, float]] | None:
    """Ask configured LLM chain for 3 realistic rewards + estimated real cost in TND."""
    system_prompt = (
        "You design loyalty rewards for small businesses in Tunisia. "
        "Return ONLY valid JSON: "
        '{"rewards":[{"title_fr":"Short French reward name (max 45 chars)","cost_dt":number}]}. '
        "Provide exactly 3 progressive tiers (small, medium, VIP) matching the niche and ticket size."
    )
    user_prompt = (
        f"Niche: {niche}. Average customer spend per visit/order: {ticket_dt:.1f} TND. "
        "Estimate realistic business cost in TND (cost_dt) for each of the 3 rewards."
    )

    raw_obj: dict[str, Any] | None = None

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        try:
            req = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=json.dumps(
                    {
                        "model": os.getenv("GROQ_TEXT_MODEL", "llama-3.3-70b-versatile"),
                        "temperature": 0.4,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    }
                ).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {groq_key}",
                    "Content-Type": "application/json",
                    "User-Agent": "CartLabWizard/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw_obj = _extract_json_object(data["choices"][0]["message"]["content"])
        except Exception:
            raw_obj = None

    if raw_obj is None:
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            try:
                model = os.getenv("GEMINI_TEXT_MODEL", "gemini-2.0-flash").strip()
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model}:generateContent?key={gemini_key}"
                )
                req = urllib.request.Request(
                    url,
                    data=json.dumps(
                        {
                            "contents": [
                                {
                                    "parts": [
                                        {"text": f"{system_prompt}\n\n{user_prompt}"}
                                    ]
                                }
                            ],
                            "generationConfig": {
                                "temperature": 0.4,
                                "responseMimeType": "application/json",
                            },
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=12) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                raw_obj = _extract_json_object(text)
            except Exception:
                raw_obj = None

    if not isinstance(raw_obj, dict) or not isinstance(raw_obj.get("rewards"), list):
        return None

    parsed: list[tuple[str, float]] = []
    for item in raw_obj["rewards"][:3]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title_fr") or "").strip()[:60]
        try:
            cost = float(item.get("cost_dt"))
        except (TypeError, ValueError):
            continue
        if not title or cost <= 0:
            continue
        # Clamp unrealistic AI estimates relative to average ticket
        clamped_cost = max(1.0, min(cost, ticket_dt * 4.0))
        parsed.append((title, round(clamped_cost, 2)))

    return parsed if len(parsed) == 3 else None


def compute_loyalty_wizard_plan(
    *,
    niche: str,
    average_ticket_dt: float,
    budget_pct: int,
    mode: str = "points",
) -> dict[str, Any]:
    """
    Generate a cached, financially balanced loyalty program for the owner's niche,
    ticket size (DT), and target reward budget % (typically 5-8%).
    """
    clean_niche = niche if niche in VALID_NICHES else "general"
    ticket = max(2.0, min(float(average_ticket_dt), 5000.0))
    budget = max(3, min(int(budget_pct), 15))
    clean_mode = "stamps" if mode == "stamps" else "points"

    ticket_bucket = round(ticket / 5.0) * 5 or 5
    cache_key = f"loyalty:wizard:v1:{clean_niche}:{ticket_bucket}:{budget}:{clean_mode}"
    cached = cache.get(cache_key)
    if cached is not None:
        return {**cached, "cached": True}

    ai_rewards = _call_loyalty_ai(clean_niche, ticket)
    source = "ai"
    if ai_rewards is None:
        source = "preset"
        multipliers = NICHE_FALLBACK_REWARDS[clean_niche]
        ai_rewards = [
            (title, round(max(1.5, ticket * mult), 2))
            for title, mult in multipliers
        ]

    # Deterministic points math: 1 point ~= 1 DT spent (easy to explain to clients)
    points_per_purchase = max(5, int(round(ticket / 5.0) * 5))
    points_per_visit = max(5, int(round((points_per_purchase * 0.35) / 5.0) * 5))
    points_per_referral = max(15, int(round((points_per_purchase * 1.5) / 5.0) * 5))

    tiers: list[dict[str, Any]] = []
    last_cost = 0
    for title, cost_dt in sorted(ai_rewards, key=lambda r: r[1]):
        required_spend = cost_dt / (budget / 100.0)
        visits_needed = max(2.0, required_spend / ticket)
        raw_points = int(round((visits_needed * points_per_purchase) / 10.0) * 10)
        points_cost = max(50, raw_points, last_cost + 40)
        last_cost = points_cost
        tiers.append(
            {
                "title_fr": title,
                "estimated_cost_dt": round(cost_dt, 2),
                "points_cost": points_cost,
                "visits_estimate": round(visits_needed, 1),
            }
        )

    stamps_required = max(5, min(12, round(100 / budget * 0.6)))
    result = {
        "niche": clean_niche,
        "average_ticket_dt": round(ticket, 2),
        "budget_pct": budget,
        "mode": clean_mode,
        "source": source,
        "points_per_visit": points_per_visit,
        "points_per_purchase": points_per_purchase,
        "points_per_referral": points_per_referral,
        "stamps_required": stamps_required,
        "reward_text": tiers[0]["title_fr"],
        "tiers": tiers,
    }
    cache.set(cache_key, result, timeout=86400)
    return {**result, "cached": False}
