"""Short Turkish tactical explanation generator for recommended moves."""

from __future__ import annotations

from typing import Optional

from engine.models import Move, SimulationResult, SpecialType
from .evaluator import SubScores

_COMBO_LABELS_TR: dict[str, str] = {
    "C+C": "Çift Renk Bombası tüm tahtayı temizler",
    "C+W": "Renk Bombası + Paketli kombosu",
    "C+S": "Renk Bombası + Çizgili kombosu",
    "C+F": "Renk Bombası + Balık kombosu",
    "W+W": "Çift Paketli 5×5 çift patlama",
    "S+W": "Çizgili + Paketli dev 3×3 artı",
    "S+S": "Çizgili + Çizgili artı temizleme",
    "C+N": "Renk Bombasıyla aynı rengin tamamını temizler",
    "F+W": "Balık + Paketli hedef patlatma",
    "F+S": "Balık + Çizgili hedef ışını",
    "F+F": "Çift Balık çoklu hedef vuruşu",
}

_SPECIAL_LABELS_TR: dict[SpecialType, str] = {
    SpecialType.COLOR_BOMB: "Renk Bombası oluşturur",
    SpecialType.WRAPPED: "Paketli şeker oluşturur",
    SpecialType.STRIPED_H: "Yatay Çizgili oluşturur",
    SpecialType.STRIPED_V: "Dikey Çizgili oluşturur",
    SpecialType.JELLY_FISH: "Jöle Balığı oluşturur",
}


def build_explanation_tr(
    move: Move,
    sim: SimulationResult,
    sub_scores: SubScores,
    emergency_tier: int = 0,
    followup_reason: Optional[str] = None,
) -> str:
    """Produce a concise single-line Turkish tactical explanation."""
    reasons: list[str] = []

    if emergency_tier == 2 and sim.bombs_defused > 0:
        reasons.append(f"KRİTİK: {sim.bombs_defused} bombayı imha eder")
    elif emergency_tier == 1:
        reasons.append("KRİTİK: sonraki hamlede bomba imhası hazırlar")

    if sim.combo_type in _COMBO_LABELS_TR:
        reasons.append(_COMBO_LABELS_TR[sim.combo_type])
    elif sim.specials_created:
        sp = sim.specials_created[0]
        if sp in _SPECIAL_LABELS_TR:
            reasons.append(_SPECIAL_LABELS_TR[sp])

    if sim.ingredients_collected > 0:
        reasons.append(f"{sim.ingredients_collected} malzeme toplar")
    elif sim.ingredient_drop_distance > 0:
        reasons.append(f"malzemeyi {sim.ingredient_drop_distance} satır indirir")

    if sim.jelly_cleared > 0:
        if sim.jelly_corner_cleared > 0:
            reasons.append(f"{sim.jelly_cleared} jöleye vurur ({sim.jelly_corner_cleared} köşe/alt)")
        else:
            reasons.append(f"{sim.jelly_cleared} jöleye vurur")

    if sim.chocolate_cleared > 0:
        reasons.append(f"{sim.chocolate_cleared} çikolatayı kırar")
    elif sim.blockers_damaged > 0:
        reasons.append(f"{sim.blockers_damaged} engele hasar verir")

    if sim.locks_broken > 0:
        reasons.append(f"{sim.locks_broken} kilidi açar")

    if followup_reason:
        reasons.append(f"kurulum: {followup_reason}")

    if sim.cascade_steps > 0:
        reasons.append(f"{sim.cascade_steps} şelale tetikler")
    elif sub_scores.cascade_potential >= 0.62 and len(reasons) < 3:
        reasons.append("alt satır şelale potansiyeli yüksek")

    if not reasons:
        reasons.append(f"{sim.candies_cleared} şeker temizler")

    summary = " + ".join(reasons[:3])
    return f"Öneri: ({move.label()}) — {summary}"
