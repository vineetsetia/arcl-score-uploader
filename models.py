"""Data models for cricket scorecard data."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class BattingEntry:
    name: str
    how_out: str  # e.g. "c Vignesh S b Harshal K", "b Aamin L", "not out", "run out (Gautam P)"
    fielder: Optional[str] = None  # fielder involved in dismissal
    bowler: Optional[str] = None  # bowler who took the wicket
    runs: int = 0
    balls: int = 0
    fours: int = 0
    sixes: int = 0
    strike_rate: float = 0.0


@dataclass
class BowlingEntry:
    name: str
    overs: str = "0"
    maidens: int = 0
    no_balls: int = 0
    wides: int = 0
    runs: int = 0
    wickets: int = 0
    economy: float = 0.0


@dataclass
class Extras:
    byes: int = 0
    leg_byes: int = 0
    wides: int = 0
    no_balls: int = 0
    total: int = 0


@dataclass
class Innings:
    team_name: str
    batting: list[BattingEntry] = field(default_factory=list)
    bowling: list[BowlingEntry] = field(default_factory=list)
    extras: Extras = field(default_factory=Extras)
    total_runs: int = 0
    total_wickets: int = 0
    total_overs: str = "0"
    did_not_bat: list[str] = field(default_factory=list)
    fall_of_wickets: list[str] = field(default_factory=list)


@dataclass
class MatchData:
    team1: str = ""
    team2: str = ""
    date: str = ""
    venue: str = ""
    toss_winner: str = ""
    toss_decision: str = ""
    result: str = ""
    man_of_match: str = ""
    umpire: str = ""
    first_innings: Innings = field(default_factory=lambda: Innings(""))
    second_innings: Innings = field(default_factory=lambda: Innings(""))


@dataclass
class NameMapping:
    """Tracks how a CricClubs name was mapped to an ARCL dropdown name."""
    cricclubs_name: str
    arcl_name: Optional[str] = None
    confidence: float = 0.0
    matched: bool = False
    message: str = ""
