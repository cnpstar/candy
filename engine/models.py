"""Core data models for Candy Crush Saga board states, moves, and simulation results."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
from typing import Iterable, Optional, Sequence


class CandyColor(Enum):
    NONE = 0
    RED = 1
    BLUE = 2
    GREEN = 3
    YELLOW = 4
    ORANGE = 5
    PURPLE = 6
    UNKNOWN = 7


class SpecialType(Enum):
    NONE = 0
    STRIPED_H = 1
    STRIPED_V = 2
    WRAPPED = 3
    COLOR_BOMB = 4
    JELLY_FISH = 5


class BlockerType(Enum):
    NONE = 0
    FROSTING = 1
    CHOCOLATE = 2
    DARK_CHOCOLATE = 3
    LICORICE_SWIRL = 4


class ObjectiveMode(Enum):
    JELLY = "jelly"
    INGREDIENTS = "ingredients"
    ORDER = "order"
    BLOCKERS = "blockers"
    GENERAL = "general"


BASIC_COLORS: frozenset[CandyColor] = frozenset(
    {
        CandyColor.RED,
        CandyColor.BLUE,
        CandyColor.GREEN,
        CandyColor.YELLOW,
        CandyColor.ORANGE,
        CandyColor.PURPLE,
    }
)

IMMOVABLE_BLOCKERS: frozenset[BlockerType] = frozenset(
    {
        BlockerType.FROSTING,
        BlockerType.CHOCOLATE,
        BlockerType.DARK_CHOCOLATE,
    }
)


def col_to_label(col: int) -> str:
    """Convert 0-based column index to A..Z (AA.. for >=26)."""
    label = ""
    idx = col
    while True:
        label = chr(ord("A") + (idx % 26)) + label
        idx = idx // 26 - 1
        if idx < 0:
            break
    return label


@dataclass
class Cell:
    is_hole: bool = False
    jelly_layers: int = 0
    candy_color: CandyColor = CandyColor.NONE
    special: SpecialType = SpecialType.NONE
    blocker: BlockerType = BlockerType.NONE
    blocker_layers: int = 0
    locked: bool = False
    bomb_timer: Optional[int] = None
    is_ingredient: bool = False
    confidence: float = 1.0

    def clone(self) -> "Cell":
        return Cell(
            is_hole=self.is_hole,
            jelly_layers=self.jelly_layers,
            candy_color=self.candy_color,
            special=self.special,
            blocker=self.blocker,
            blocker_layers=self.blocker_layers,
            locked=self.locked,
            bomb_timer=self.bomb_timer,
            is_ingredient=self.is_ingredient,
            confidence=self.confidence,
        )

    @property
    def is_special(self) -> bool:
        return (
            not self.is_hole
            and self.blocker not in IMMOVABLE_BLOCKERS
            and self.special != SpecialType.NONE
        )

    @property
    def is_immovable(self) -> bool:
        return not self.is_hole and (self.blocker in IMMOVABLE_BLOCKERS or self.locked)

    @property
    def has_candy(self) -> bool:
        return (
            not self.is_hole
            and self.blocker == BlockerType.NONE
            and not self.is_ingredient
            and (self.candy_color in BASIC_COLORS or self.special != SpecialType.NONE)
        )

    @property
    def is_matchable_color(self) -> bool:
        return (
            not self.is_hole
            and self.blocker == BlockerType.NONE
            and not self.is_ingredient
            and self.special != SpecialType.COLOR_BOMB
            and self.candy_color in BASIC_COLORS
        )

    @property
    def is_swappable(self) -> bool:
        if self.is_hole or self.locked or self.blocker in IMMOVABLE_BLOCKERS:
            return False
        if self.candy_color == CandyColor.UNKNOWN:
            return False
        return (
            self.candy_color in BASIC_COLORS
            or self.special != SpecialType.NONE
            or self.is_ingredient
            or self.blocker == BlockerType.LICORICE_SWIRL
        )

    @property
    def can_fall(self) -> bool:
        if self.is_hole or self.locked or self.blocker in IMMOVABLE_BLOCKERS:
            return False
        return (
            self.candy_color != CandyColor.NONE
            or self.special != SpecialType.NONE
            or self.is_ingredient
            or self.blocker == BlockerType.LICORICE_SWIRL
        )

    @property
    def is_empty_fillable(self) -> bool:
        return (
            not self.is_hole
            and self.blocker == BlockerType.NONE
            and not self.is_ingredient
            and self.candy_color == CandyColor.NONE
            and self.special == SpecialType.NONE
        )

    def clear_content(self) -> None:
        """Remove candy/special/blocker/ingredient content while keeping hole/jelly layer."""
        self.candy_color = CandyColor.NONE
        self.special = SpecialType.NONE
        self.blocker = BlockerType.NONE
        self.blocker_layers = 0
        self.locked = False
        self.bomb_timer = None
        self.is_ingredient = False

    def swap_content_with(self, other: "Cell") -> None:
        """Swap movable content between two cells while preserving board-layer state."""
        (
            self.candy_color,
            other.candy_color,
        ) = (other.candy_color, self.candy_color)
        self.special, other.special = other.special, self.special
        self.blocker, other.blocker = other.blocker, self.blocker
        (
            self.blocker_layers,
            other.blocker_layers,
        ) = (other.blocker_layers, self.blocker_layers)
        self.bomb_timer, other.bomb_timer = other.bomb_timer, self.bomb_timer
        (
            self.is_ingredient,
            other.is_ingredient,
        ) = (other.is_ingredient, self.is_ingredient)
        self.confidence, other.confidence = other.confidence, self.confidence

    def signature_tuple(self) -> tuple:
        return (
            self.is_hole,
            self.jelly_layers,
            self.candy_color.value,
            self.special.value,
            self.blocker.value,
            self.blocker_layers,
            self.locked,
            self.bomb_timer,
            self.is_ingredient,
        )

    def short_code(self) -> str:
        """Compact diagnostic representation of a cell."""
        if self.is_hole:
            return "."
        if self.blocker == BlockerType.FROSTING:
            base = f"F{self.blocker_layers or 1}"
        elif self.blocker == BlockerType.CHOCOLATE:
            base = "CH"
        elif self.blocker == BlockerType.DARK_CHOCOLATE:
            base = f"DC{self.blocker_layers or 1}"
        elif self.blocker == BlockerType.LICORICE_SWIRL:
            base = "LS"
        elif self.is_ingredient:
            base = "ING"
        elif self.special == SpecialType.COLOR_BOMB:
            base = "CB"
        elif self.candy_color == CandyColor.UNKNOWN:
            base = "?"
        elif self.candy_color == CandyColor.NONE:
            base = "_"
        else:
            color_ch = self.candy_color.name[0]
            if self.special == SpecialType.STRIPED_H:
                base = f"{color_ch}H"
            elif self.special == SpecialType.STRIPED_V:
                base = f"{color_ch}V"
            elif self.special == SpecialType.WRAPPED:
                base = f"{color_ch}W"
            elif self.special == SpecialType.JELLY_FISH:
                base = f"{color_ch}F"
            else:
                base = color_ch
        if self.bomb_timer is not None:
            base += f"b{self.bomb_timer}"
        if self.locked:
            base += "L"
        if self.jelly_layers > 0:
            base += f"j{self.jelly_layers}"
        return base


@dataclass(frozen=True)
class Move:
    r1: int
    c1: int
    r2: int
    c2: int

    @property
    def is_horizontal(self) -> bool:
        return self.r1 == self.r2

    def canonical(self) -> "Move":
        if (self.r1, self.c1) <= (self.r2, self.c2):
            return self
        return Move(self.r2, self.c2, self.r1, self.c1)

    def label(self) -> str:
        m = self.canonical()
        return f"{col_to_label(m.c1)}{m.r1 + 1} ↔ {col_to_label(m.c2)}{m.r2 + 1}"


@dataclass(frozen=True)
class LevelGoal:
    mode: ObjectiveMode = ObjectiveMode.GENERAL
    order_colors: tuple[CandyColor, ...] = ()
    order_specials: tuple[SpecialType, ...] = ()
    ingredient_exit_rows: Optional[tuple[tuple[int, int], ...]] = None


_COLOR_MAP: dict[str, CandyColor] = {
    "R": CandyColor.RED,
    "B": CandyColor.BLUE,
    "G": CandyColor.GREEN,
    "Y": CandyColor.YELLOW,
    "O": CandyColor.ORANGE,
    "P": CandyColor.PURPLE,
}


def _parse_cell_token(token: str) -> Cell:
    t = token.strip()
    if t == ".":
        return Cell(is_hole=True)
    if t == "_":
        return Cell()
    if t == "?":
        return Cell(candy_color=CandyColor.UNKNOWN)

    jelly = 0
    if "j2" in t:
        jelly = 2
        t = t.replace("j2", "")
    elif "j1" in t:
        jelly = 1
        t = t.replace("j1", "")

    locked = False
    if t.endswith("L") and t != "LS":
        locked = True
        t = t[:-1]

    bomb_timer: Optional[int] = None
    if "b" in t:
        idx = t.index("b")
        timer_part = t[idx + 1 :]
        if timer_part.isdigit():
            bomb_timer = int(timer_part)
            t = t[:idx]

    if t == "ING":
        return Cell(is_ingredient=True, jelly_layers=jelly, locked=locked)
    if t == "CB":
        return Cell(special=SpecialType.COLOR_BOMB, jelly_layers=jelly, locked=locked)
    if t == "CH":
        return Cell(blocker=BlockerType.CHOCOLATE, blocker_layers=1, jelly_layers=jelly)
    if t.startswith("DC"):
        layers = int(t[2:]) if len(t) > 2 and t[2:].isdigit() else 2
        return Cell(blocker=BlockerType.DARK_CHOCOLATE, blocker_layers=layers, jelly_layers=jelly)
    if t == "LS":
        return Cell(blocker=BlockerType.LICORICE_SWIRL, blocker_layers=1, jelly_layers=jelly)
    if t.startswith("F") and len(t) >= 1 and (len(t) == 1 or t[1:].isdigit()):
        layers = int(t[1:]) if len(t) > 1 else 1
        return Cell(blocker=BlockerType.FROSTING, blocker_layers=layers, jelly_layers=jelly)

    if t == "JF":
        return Cell(
            candy_color=CandyColor.RED,
            special=SpecialType.JELLY_FISH,
            jelly_layers=jelly,
            locked=locked,
        )

    if t and t[0] in _COLOR_MAP:
        color = _COLOR_MAP[t[0]]
        suffix = t[1:]
        special = SpecialType.NONE
        if suffix == "H":
            special = SpecialType.STRIPED_H
        elif suffix == "V":
            special = SpecialType.STRIPED_V
        elif suffix == "W":
            special = SpecialType.WRAPPED
        elif suffix == "F":
            special = SpecialType.JELLY_FISH
        elif suffix != "":
            raise ValueError(f"Unknown cell token suffix in '{token}'")
        return Cell(
            candy_color=color,
            special=special,
            jelly_layers=jelly,
            locked=locked,
            bomb_timer=bomb_timer,
        )

    raise ValueError(f"Unrecognized cell token: '{token}'")


@dataclass
class BoardState:
    rows: int
    cols: int
    grid: list[list[Cell]]

    def clone(self) -> "BoardState":
        return BoardState(
            rows=self.rows,
            cols=self.cols,
            grid=[[cell.clone() for cell in row] for row in self.grid],
        )

    def in_bounds(self, r: int, c: int) -> bool:
        return 0 <= r < self.rows and 0 <= c < self.cols

    def cell(self, r: int, c: int) -> Cell:
        return self.grid[r][c]

    def board_hash(self) -> str:
        """Deterministic fast digest used for idle lock and beam-search deduplication."""
        hasher = hashlib.blake2b(digest_size=12)
        buf = bytearray()
        buf.append(self.rows & 0xFF)
        buf.append(self.cols & 0xFF)
        for row in self.grid:
            for c in row:
                flags = (
                    (1 if c.is_hole else 0)
                    | (2 if c.locked else 0)
                    | (4 if c.is_ingredient else 0)
                )
                buf.append(flags)
                buf.append((c.jelly_layers & 0x0F) | ((c.candy_color.value & 0x0F) << 4))
                buf.append((c.special.value & 0x0F) | ((c.blocker.value & 0x0F) << 4))
                buf.append(c.blocker_layers & 0xFF)
                buf.append(0xFF if c.bomb_timer is None else max(0, min(254, c.bomb_timer)))
        hasher.update(buf)
        return hasher.hexdigest()

    def is_corner_or_edge_jelly(self, r: int, c: int) -> bool:
        if not self.in_bounds(r, c) or self.grid[r][c].jelly_layers <= 0:
            return False
        active_neighbors = 0
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if self.in_bounds(nr, nc) and not self.grid[nr][nc].is_hole:
                active_neighbors += 1
        return active_neighbors <= 3 or r >= self.rows - 2

    def min_bomb_timer(self) -> Optional[int]:
        timers = [
            cell.bomb_timer
            for row in self.grid
            for cell in row
            if cell.bomb_timer is not None and not cell.is_hole
        ]
        return min(timers) if timers else None

    def count_chocolate(self) -> int:
        return sum(
            1
            for row in self.grid
            for cell in row
            if not cell.is_hole
            and cell.blocker in (BlockerType.CHOCOLATE, BlockerType.DARK_CHOCOLATE)
        )

    def ingredient_positions(self) -> list[tuple[int, int]]:
        return [
            (r, c)
            for r in range(self.rows)
            for c in range(self.cols)
            if not self.grid[r][c].is_hole and self.grid[r][c].is_ingredient
        ]

    def bottom_active_row_per_col(self) -> list[int]:
        result: list[int] = []
        for c in range(self.cols):
            exit_r = -1
            for r in range(self.rows - 1, -1, -1):
                if not self.grid[r][c].is_hole:
                    exit_r = r
                    break
            result.append(exit_r)
        return result

    def to_ascii(self) -> str:
        return "\n".join(
            " ".join(f"{cell.short_code():>4}" for cell in row) for row in self.grid
        )

    @classmethod
    def from_ascii(cls, text: str) -> "BoardState":
        lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
        grid = [[_parse_cell_token(tok) for tok in line.split()] for line in lines]
        rows = len(grid)
        cols = len(grid[0]) if rows > 0 else 0
        for row in grid:
            if len(row) != cols:
                raise ValueError("All rows in ASCII board must have the same number of columns")
        return cls(rows=rows, cols=cols, grid=grid)

    @classmethod
    def empty(cls, rows: int, cols: int) -> "BoardState":
        return cls(rows=rows, cols=cols, grid=[[Cell() for _ in range(cols)] for _ in range(rows)])


@dataclass
class SimulationResult:
    board: BoardState
    valid: bool
    combo_type: str = "NONE"
    candies_cleared: int = 0
    color_cleared_counts: dict[CandyColor, int] = field(default_factory=dict)
    specials_created: list[SpecialType] = field(default_factory=list)
    specials_triggered: list[SpecialType] = field(default_factory=list)
    jelly_cleared: int = 0
    jelly_corner_cleared: int = 0
    blockers_damaged: int = 0
    chocolate_cleared: int = 0
    locks_broken: int = 0
    bombs_defused: int = 0
    ingredients_collected: int = 0
    ingredient_drop_distance: int = 0
    cascade_steps: int = 0
    deepest_cleared_row: int = 0
    chocolate_would_spread: bool = False
    min_remaining_bomb_timer: Optional[int] = None
    bomb_exploded: bool = False
