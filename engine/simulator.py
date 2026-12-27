"""Deterministic Candy Crush Saga board simulator without hallucinated refills."""

from __future__ import annotations

from collections import Counter
from typing import Optional

from .combos import (
    classify_combo,
    find_color_positions,
    get_col_beam_hits,
    get_row_beam_hits,
    get_square_hits,
    pick_fish_targets,
)
from .models import (
    BASIC_COLORS,
    IMMOVABLE_BLOCKERS,
    BlockerType,
    BoardState,
    CandyColor,
    LevelGoal,
    Move,
    SimulationResult,
    SpecialType,
)
from .rules import (
    determine_special_creation,
    find_match_groups,
    is_legal_swap,
)


def _apply_gravity_no_hallucination(board: BoardState) -> int:
    """Drop movable cells across holes and fill top empty slots with UNKNOWN.

    Immovable cells (FROSTING, CHOCOLATE, DARK_CHOCOLATE, or locked candies)
    act as segment barriers so candies above them never tunnel through.
    Returns total downward row distance moved by ingredients.
    """
    ingredient_drop = 0

    for c in range(board.cols):
        segment_slots: list[int] = []

        def flush_segment(slots: list[int]) -> None:
            nonlocal ingredient_drop
            if not slots:
                return
            falling: list[tuple[int, dict]] = []
            for r in slots:
                cell = board.grid[r][c]
                if cell.can_fall:
                    falling.append(
                        (
                            r,
                            {
                                "candy_color": cell.candy_color,
                                "special": cell.special,
                                "blocker": cell.blocker,
                                "blocker_layers": cell.blocker_layers,
                                "bomb_timer": cell.bomb_timer,
                                "is_ingredient": cell.is_ingredient,
                                "confidence": cell.confidence,
                            },
                        )
                    )
                    cell.clear_content()

            # Place falling contents at bottom-most available slots in this segment
            write_idx = len(slots) - 1
            for src_r, payload in reversed(falling):
                dst_r = slots[write_idx]
                write_idx -= 1
                dst = board.grid[dst_r][c]
                dst.candy_color = payload["candy_color"]
                dst.special = payload["special"]
                dst.blocker = payload["blocker"]
                dst.blocker_layers = payload["blocker_layers"]
                dst.bomb_timer = payload["bomb_timer"]
                dst.is_ingredient = payload["is_ingredient"]
                dst.confidence = payload["confidence"]
                if payload["is_ingredient"] and dst_r > src_r:
                    ingredient_drop += dst_r - src_r

            # Mark remaining unfilled active slots as UNKNOWN (no random colors!)
            while write_idx >= 0:
                empty_r = slots[write_idx]
                write_idx -= 1
                dst = board.grid[empty_r][c]
                if dst.is_empty_fillable:
                    dst.candy_color = CandyColor.UNKNOWN
                    dst.confidence = 1.0

        for r in range(board.rows):
            cell = board.grid[r][c]
            if cell.is_hole:
                continue
            if cell.is_immovable:
                flush_segment(segment_slots)
                segment_slots = []
            else:
                segment_slots.append(r)
        flush_segment(segment_slots)

    return ingredient_drop


def _collect_ingredients(
    board: BoardState,
    goal: Optional[LevelGoal] = None,
) -> int:
    collected = 0
    if goal and goal.ingredient_exit_rows:
        exits = set(goal.ingredient_exit_rows)
    else:
        bottom_rows = board.bottom_active_row_per_col()
        exits = {(r, c) for c, r in enumerate(bottom_rows) if r >= 0}

    for r, c in exits:
        if board.in_bounds(r, c):
            cell = board.grid[r][c]
            if not cell.is_hole and cell.is_ingredient:
                cell.clear_content()
                collected += 1
    return collected


def _check_chocolate_would_spread(board: BoardState) -> bool:
    for r in range(board.rows):
        for c in range(board.cols):
            cell = board.grid[r][c]
            if cell.is_hole or cell.blocker not in (
                BlockerType.CHOCOLATE,
                BlockerType.DARK_CHOCOLATE,
            ):
                continue
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nr, nc = r + dr, c + dc
                if not board.in_bounds(nr, nc):
                    continue
                nb = board.grid[nr][nc]
                if not nb.is_hole and nb.blocker == BlockerType.NONE and not nb.is_ingredient:
                    if nb.candy_color in BASIC_COLORS or nb.special != SpecialType.NONE:
                        return True
    return False


def simulate_move(
    board: BoardState,
    move: Move,
    goal: Optional[LevelGoal] = None,
    max_cascades: int = 12,
) -> SimulationResult:
    """Simulate a single move with full combos, blocker damage, wrapped 2nd blast, and cascades."""
    if not is_legal_swap(board, move):
        return SimulationResult(board=board.clone(), valid=False)

    sim = board.clone()
    chocolate_before = sim.count_chocolate()

    color_counts: Counter[CandyColor] = Counter()
    specials_created: list[SpecialType] = []
    specials_triggered: list[SpecialType] = []
    candies_cleared = 0
    jelly_cleared = 0
    jelly_corner_cleared = 0
    blockers_damaged = 0
    chocolate_cleared = 0
    locks_broken = 0
    bombs_defused = 0
    ingredients_collected = 0
    ingredient_drop_distance = 0
    cascade_steps = 0
    deepest_cleared_row = 0

    def damage_cell(
        r: int,
        c: int,
        *,
        is_direct: bool,
        allow_jelly: bool,
        damaged_blockers_this_wave: set[tuple[int, int]],
        visited_specials: set[tuple[int, int]],
        pending_wrapped: set[tuple[int, int]],
        queue_special: list[tuple[int, int, SpecialType, CandyColor]],
        skip_special_trigger: set[tuple[int, int]],
    ) -> None:
        nonlocal candies_cleared, jelly_cleared, jelly_corner_cleared
        nonlocal blockers_damaged, chocolate_cleared, locks_broken
        nonlocal bombs_defused, deepest_cleared_row

        if not sim.in_bounds(r, c):
            return
        cell = sim.grid[r][c]
        if cell.is_hole:
            return

        if cell.is_ingredient:
            return

        # Handle blockers
        if cell.blocker != BlockerType.NONE:
            if (r, c) in damaged_blockers_this_wave:
                return
            damaged_blockers_this_wave.add((r, c))
            blockers_damaged += 1
            was_choc = cell.blocker in (BlockerType.CHOCOLATE, BlockerType.DARK_CHOCOLATE)
            cell.blocker_layers -= 1
            if cell.blocker_layers <= 0:
                if was_choc:
                    chocolate_cleared += 1
                cell.blocker = BlockerType.NONE
                cell.blocker_layers = 0
            if allow_jelly and is_direct and cell.jelly_layers > 0:
                pass  # Frosting/Chocolate protects jelly beneath until destroyed
            return

        if not is_direct:
            return

        # Clear jelly on direct hit if no blocker remained
        if allow_jelly and cell.jelly_layers > 0:
            is_corner = sim.is_corner_or_edge_jelly(r, c)
            cell.jelly_layers -= 1
            jelly_cleared += 1
            if is_corner:
                jelly_corner_cleared += 1

        # Licorice lock absorbs candy destruction once
        if cell.locked:
            cell.locked = False
            locks_broken += 1
            return

        # Candy or special present
        if cell.candy_color == CandyColor.UNKNOWN:
            return

        had_bomb = cell.bomb_timer is not None
        sp = cell.special
        col = cell.candy_color

        if sp == SpecialType.NONE and col == CandyColor.NONE:
            return

        if col in BASIC_COLORS:
            color_counts[col] += 1
        candies_cleared += 1
        if r > deepest_cleared_row:
            deepest_cleared_row = r
        if had_bomb:
            bombs_defused += 1

        if (
            sp != SpecialType.NONE
            and (r, c) not in visited_specials
            and (r, c) not in skip_special_trigger
        ):
            visited_specials.add((r, c))
            specials_triggered.append(sp)
            if sp == SpecialType.WRAPPED:
                pending_wrapped.add((r, c))
            queue_special.append((r, c, sp, col))

        cell.clear_content()

    def run_special_chain(
        queue_special: list[tuple[int, int, SpecialType, CandyColor]],
        damaged_blockers_this_wave: set[tuple[int, int]],
        visited_specials: set[tuple[int, int]],
        pending_wrapped: set[tuple[int, int]],
        skip_special_trigger: set[tuple[int, int]],
    ) -> None:
        while queue_special:
            sr, sc, sp, col = queue_special.pop(0)
            targets: list[tuple[int, int]] = []
            if sp == SpecialType.STRIPED_H:
                targets = get_row_beam_hits(sim, sr, sc)
            elif sp == SpecialType.STRIPED_V:
                targets = get_col_beam_hits(sim, sr, sc)
            elif sp == SpecialType.WRAPPED:
                targets = get_square_hits(sim, sr, sc, radius=1)
            elif sp == SpecialType.COLOR_BOMB:
                # Chained color bomb removes most abundant color deterministically
                counts = Counter(
                    cell.candy_color
                    for row in sim.grid
                    for cell in row
                    if cell.is_matchable_color
                )
                target_color = counts.most_common(1)[0][0] if counts else CandyColor.RED
                targets = find_color_positions(sim, target_color)
            elif sp == SpecialType.JELLY_FISH:
                targets = pick_fish_targets(sim, count=1, exclude={(sr, sc)})

            for tr, tc in targets:
                damage_cell(
                    tr,
                    tc,
                    is_direct=True,
                    allow_jelly=True,
                    damaged_blockers_this_wave=damaged_blockers_this_wave,
                    visited_specials=visited_specials,
                    pending_wrapped=pending_wrapped,
                    queue_special=queue_special,
                    skip_special_trigger=skip_special_trigger,
                )

    def damage_adjacent_blockers(
        origin_cells: set[tuple[int, int]],
        damaged_blockers_this_wave: set[tuple[int, int]],
        visited_specials: set[tuple[int, int]],
        pending_wrapped: set[tuple[int, int]],
        queue_special: list[tuple[int, int, SpecialType, CandyColor]],
        skip_special_trigger: set[tuple[int, int]],
    ) -> None:
        for rr, cc in origin_cells:
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nr, nc = rr + dr, cc + dc
                if not sim.in_bounds(nr, nc):
                    continue
                if sim.grid[nr][nc].blocker != BlockerType.NONE:
                    damage_cell(
                        nr,
                        nc,
                        is_direct=False,
                        allow_jelly=False,
                        damaged_blockers_this_wave=damaged_blockers_this_wave,
                        visited_specials=visited_specials,
                        pending_wrapped=pending_wrapped,
                        queue_special=queue_special,
                        skip_special_trigger=skip_special_trigger,
                    )

    def resolve_wrapped_second_blasts(pending_wrapped: set[tuple[int, int]]) -> None:
        nonlocal ingredient_drop_distance, ingredients_collected
        current = list(pending_wrapped)
        pending_wrapped.clear()
        if not current:
            return

        # Re-create wrapped markers briefly? No, blast around settled position if tracked.
        # Note: in our gravity model, wrapped blasts happen around their cleared cell
        # or shifted position; apply 2nd wave directly at each tracked center.
        damaged_blockers_this_wave: set[tuple[int, int]] = set()
        visited_specials: set[tuple[int, int]] = set()
        next_pending: set[tuple[int, int]] = set()
        queue_special: list[tuple[int, int, SpecialType, CandyColor]] = []

        for wr, wc in current:
            for tr, tc in get_square_hits(sim, wr, wc, radius=1):
                damage_cell(
                    tr,
                    tc,
                    is_direct=True,
                    allow_jelly=True,
                    damaged_blockers_this_wave=damaged_blockers_this_wave,
                    visited_specials=visited_specials,
                    pending_wrapped=next_pending,
                    queue_special=queue_special,
                    skip_special_trigger=set(),
                )
        run_special_chain(
            queue_special,
            damaged_blockers_this_wave,
            visited_specials,
            next_pending,
            set(),
        )
        ingredient_drop_distance += _apply_gravity_no_hallucination(sim)
        ingredients_collected += _collect_ingredients(sim, goal)
        if next_pending:
            resolve_wrapped_second_blasts(next_pending)

    # Execute swap
    p1 = (move.r1, move.c1)
    p2 = (move.r2, move.c2)
    sim.grid[move.r1][move.c1].swap_content_with(sim.grid[move.r2][move.c2])

    combo_type = classify_combo(sim.grid[move.r1][move.c1], sim.grid[move.r2][move.c2])
    pending_wrapped: set[tuple[int, int]] = set()
    pending_double_5x5: list[tuple[int, int]] = []
    pending_color_wrapped: list[tuple[int, int]] = []

    if combo_type != "NONE":
        # Direct special / combo activation
        damaged_blockers: set[tuple[int, int]] = set()
        visited_specials: set[tuple[int, int]] = {p1, p2}
        queue_special: list[tuple[int, int, SpecialType, CandyColor]] = []
        skip_set: set[tuple[int, int]] = set()
        origin_cells: set[tuple[int, int]] = {p1, p2}

        c1 = sim.grid[move.r1][move.c1]
        c2 = sim.grid[move.r2][move.c2]
        color1, color2 = c1.candy_color, c2.candy_color
        target_color_hint = color1 if color1 in BASIC_COLORS else color2
        specials_triggered.extend([s for s in (c1.special, c2.special) if s != SpecialType.NONE])
        for pos, cell in ((p1, c1), (p2, c2)):
            if cell.candy_color in BASIC_COLORS:
                color_counts[cell.candy_color] += 1
            candies_cleared += 1
            if pos[0] > deepest_cleared_row:
                deepest_cleared_row = pos[0]
            if cell.bomb_timer is not None:
                bombs_defused += 1
            if cell.jelly_layers > 0:
                is_corner = sim.is_corner_or_edge_jelly(pos[0], pos[1])
                cell.jelly_layers -= 1
                jelly_cleared += 1
                if is_corner:
                    jelly_corner_cleared += 1
            cell.clear_content()

        center_r, center_c = p2
        hit_targets: list[tuple[int, int]] = []

        if combo_type == "S+S":
            hit_targets.extend(get_row_beam_hits(sim, center_r, center_c))
            hit_targets.extend(get_col_beam_hits(sim, center_r, center_c))
        elif combo_type == "S+W":
            for dr in (-1, 0, 1):
                if 0 <= center_r + dr < sim.rows:
                    hit_targets.extend(get_row_beam_hits(sim, center_r + dr, center_c))
            for dc in (-1, 0, 1):
                if 0 <= center_c + dc < sim.cols:
                    hit_targets.extend(get_col_beam_hits(sim, center_r, center_c + dc))
        elif combo_type == "W+W":
            hit_targets.extend(get_square_hits(sim, center_r, center_c, radius=2))
            pending_double_5x5.append((center_r, center_c))
        elif combo_type == "C+C":
            for rr in range(sim.rows):
                for cc in range(sim.cols):
                    if not sim.grid[rr][cc].is_hole:
                        hit_targets.append((rr, cc))
        elif combo_type == "C+N":
            target_color = target_color_hint
            found = find_color_positions(sim, target_color)
            origin_cells.update(found)
            hit_targets.extend(found)
        elif combo_type == "C+S":
            target_color = target_color_hint if target_color_hint in BASIC_COLORS else CandyColor.RED
            found = find_color_positions(sim, target_color)
            for idx, (fr, fc) in enumerate(found):
                orient = SpecialType.STRIPED_H if idx % 2 == 0 else SpecialType.STRIPED_V
                queue_special.append((fr, fc, orient, target_color))
                visited_specials.add((fr, fc))
                hit_targets.append((fr, fc))
        elif combo_type == "C+W":
            target_color = target_color_hint if target_color_hint in BASIC_COLORS else CandyColor.RED
            found = find_color_positions(sim, target_color)
            for fr, fc in found:
                hit_targets.extend(get_square_hits(sim, fr, fc, radius=1))
                pending_color_wrapped.append((fr, fc))
        elif combo_type == "C+F":
            target_color = target_color_hint
            found = find_color_positions(sim, target_color)
            hit_targets.extend(found)
            extra_fish = pick_fish_targets(sim, count=min(len(found), 3), exclude=set(found))
            hit_targets.extend(extra_fish)
        elif combo_type == "F+S":
            targets = pick_fish_targets(sim, count=1, exclude={p1, p2})
            for tr, tc in targets:
                hit_targets.extend(get_row_beam_hits(sim, tr, tc))
                hit_targets.extend(get_col_beam_hits(sim, tr, tc))
        elif combo_type == "F+W":
            targets = pick_fish_targets(sim, count=1, exclude={p1, p2})
            for tr, tc in targets:
                hit_targets.extend(get_square_hits(sim, tr, tc, radius=1))
                pending_wrapped.add((tr, tc))
        elif combo_type == "F+F":
            hit_targets.extend(pick_fish_targets(sim, count=3, exclude={p1, p2}))

        # Deduplicate preserving order
        seen_hit: set[tuple[int, int]] = set()
        for tr, tc in hit_targets:
            if (tr, tc) in seen_hit:
                continue
            seen_hit.add((tr, tc))
            damage_cell(
                tr,
                tc,
                is_direct=True,
                allow_jelly=True,
                damaged_blockers_this_wave=damaged_blockers,
                visited_specials=visited_specials,
                pending_wrapped=pending_wrapped,
                queue_special=queue_special,
                skip_special_trigger=skip_set,
            )

        if combo_type in ("C+N", "C+C"):
            damage_adjacent_blockers(
                origin_cells,
                damaged_blockers,
                visited_specials,
                pending_wrapped,
                queue_special,
                skip_set,
            )
        else:
            damage_adjacent_blockers(
                {p1, p2},
                damaged_blockers,
                visited_specials,
                pending_wrapped,
                queue_special,
                skip_set,
            )

        run_special_chain(queue_special, damaged_blockers, visited_specials, pending_wrapped, skip_set)
        ingredient_drop_distance += _apply_gravity_no_hallucination(sim)
        ingredients_collected += _collect_ingredients(sim, goal)

        # Second blast for W+W (5x5 double hit)
        if pending_double_5x5:
            dmg2: set[tuple[int, int]] = set()
            vis2: set[tuple[int, int]] = set()
            q2: list[tuple[int, int, SpecialType, CandyColor]] = []
            for cr, cc in pending_double_5x5:
                for tr, tc in get_square_hits(sim, cr, cc, radius=2):
                    damage_cell(
                        tr,
                        tc,
                        is_direct=True,
                        allow_jelly=True,
                        damaged_blockers_this_wave=dmg2,
                        visited_specials=vis2,
                        pending_wrapped=pending_wrapped,
                        queue_special=q2,
                        skip_special_trigger=set(),
                    )
            run_special_chain(q2, dmg2, vis2, pending_wrapped, set())
            ingredient_drop_distance += _apply_gravity_no_hallucination(sim)
            ingredients_collected += _collect_ingredients(sim, goal)

        # Second blast for C+W (each wrapped blasts a 2nd time)
        if pending_color_wrapped:
            dmg2 = set()
            vis2 = set()
            q2 = []
            for wr, wc in pending_color_wrapped:
                for tr, tc in get_square_hits(sim, wr, wc, radius=1):
                    damage_cell(
                        tr,
                        tc,
                        is_direct=True,
                        allow_jelly=True,
                        damaged_blockers_this_wave=dmg2,
                        visited_specials=vis2,
                        pending_wrapped=pending_wrapped,
                        queue_special=q2,
                        skip_special_trigger=set(),
                    )
            run_special_chain(q2, dmg2, vis2, pending_wrapped, set())
            ingredient_drop_distance += _apply_gravity_no_hallucination(sim)
            ingredients_collected += _collect_ingredients(sim, goal)

        if pending_wrapped:
            resolve_wrapped_second_blasts(pending_wrapped)

    # Match + cascade loop (runs after combo or as initial step for normal swap)
    swapped_positions: Optional[set[tuple[int, int]]] = {p1, p2}
    swap_is_horizontal: Optional[bool] = move.is_horizontal
    first_wave = combo_type == "NONE"

    for _step in range(max_cascades):
        groups = find_match_groups(sim)
        if not groups:
            break

        if not first_wave:
            cascade_steps += 1
        first_wave = False

        damaged_blockers = set()
        visited_specials = set()
        wave_pending_wrapped: set[tuple[int, int]] = set()
        queue_special = []
        created_anchors: dict[tuple[int, int], tuple[SpecialType, CandyColor]] = {}
        matched_cells: set[tuple[int, int]] = set()

        for group in groups:
            matched_cells.update(group.cells)
            sp_type, anchor = determine_special_creation(
                group,
                swapped_positions=swapped_positions,
                swap_is_horizontal=swap_is_horizontal,
            )
            if sp_type != SpecialType.NONE and anchor is not None:
                created_anchors[anchor] = (sp_type, group.color)

        # Damage all matched cells (skip triggering a special placed *onto* anchor)
        for r, c in matched_cells:
            damage_cell(
                r,
                c,
                is_direct=True,
                allow_jelly=True,
                damaged_blockers_this_wave=damaged_blockers,
                visited_specials=visited_specials,
                pending_wrapped=wave_pending_wrapped,
                queue_special=queue_special,
                skip_special_trigger=set(),
            )

        # Place newly created special candies at anchor cells
        for (ar, ac), (sp_type, sp_color) in created_anchors.items():
            target_cell = sim.grid[ar][ac]
            target_cell.blocker = BlockerType.NONE
            target_cell.blocker_layers = 0
            target_cell.locked = False
            target_cell.bomb_timer = None
            target_cell.is_ingredient = False
            if sp_type == SpecialType.COLOR_BOMB:
                target_cell.candy_color = CandyColor.NONE
            else:
                target_cell.candy_color = sp_color
            target_cell.special = sp_type
            specials_created.append(sp_type)

        # Damage 4-adjacent blockers around matched cells
        damage_adjacent_blockers(
            matched_cells,
            damaged_blockers,
            visited_specials,
            wave_pending_wrapped,
            queue_special,
            set(created_anchors.keys()),
        )

        # Execute chained specials hit during this match wave
        run_special_chain(
            queue_special,
            damaged_blockers,
            visited_specials,
            wave_pending_wrapped,
            set(created_anchors.keys()),
        )

        ingredient_drop_distance += _apply_gravity_no_hallucination(sim)
        ingredients_collected += _collect_ingredients(sim, goal)

        if wave_pending_wrapped:
            resolve_wrapped_second_blasts(wave_pending_wrapped)

        # Only first match wave uses swap position/direction heuristics
        swapped_positions = None
        swap_is_horizontal = None

    # End-of-turn threats
    chocolate_would_spread = (
        chocolate_before > 0
        and chocolate_cleared == 0
        and _check_chocolate_would_spread(sim)
    )

    bomb_exploded = False
    remaining_timers: list[int] = []
    for row in sim.grid:
        for cell in row:
            if not cell.is_hole and cell.bomb_timer is not None:
                cell.bomb_timer -= 1
                remaining_timers.append(cell.bomb_timer)
                if cell.bomb_timer <= 0:
                    bomb_exploded = True

    min_remaining = min(remaining_timers) if remaining_timers else None

    return SimulationResult(
        board=sim,
        valid=True,
        combo_type=combo_type,
        candies_cleared=candies_cleared,
        color_cleared_counts=dict(color_counts),
        specials_created=specials_created,
        specials_triggered=specials_triggered,
        jelly_cleared=jelly_cleared,
        jelly_corner_cleared=jelly_corner_cleared,
        blockers_damaged=blockers_damaged,
        chocolate_cleared=chocolate_cleared,
        locks_broken=locks_broken,
        bombs_defused=bombs_defused,
        ingredients_collected=ingredients_collected,
        ingredient_drop_distance=ingredient_drop_distance,
        cascade_steps=cascade_steps,
        deepest_cleared_row=deepest_cleared_row,
        chocolate_would_spread=chocolate_would_spread,
        min_remaining_bomb_timer=min_remaining,
        bomb_exploded=bomb_exploded,
    )
