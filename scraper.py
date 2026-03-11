"""Scrape cricket scorecard data from CricClubs."""

import re
from typing import Optional

import cloudscraper
from bs4 import BeautifulSoup

from models import (
    BattingEntry, BowlingEntry, Extras, Innings, MatchData,
)


def fetch_scorecard(url: str) -> str:
    """Fetch the raw HTML of a CricClubs scorecard page.

    CricClubs uses Cloudflare protection. We use cloudscraper to bypass it.
    """
    scraper = cloudscraper.create_scraper()
    resp = scraper.get(url, timeout=30)
    resp.raise_for_status()
    return resp.text


def _parse_club_and_match_id(url: str) -> tuple[str, str]:
    """Extract clubId and matchId from a CricClubs URL."""
    from urllib.parse import urlparse, parse_qs
    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    club_id = params.get("clubId", [""])[0]
    match_id = params.get("matchId", [""])[0]
    return club_id, match_id


def _clean_text(text: str) -> str:
    """Collapse whitespace in text."""
    return " ".join(text.split()).strip()


def _parse_dismissal(how_out_text: str) -> tuple[str, Optional[str], Optional[str]]:
    """Parse a dismissal string into (how_out, fielder, bowler).

    Examples:
        "c Vignesh S b Harshal K" -> ("caught", "Vignesh S", "Harshal K")
        "b Aamin L" -> ("bowled", None, "Aamin L")
        "lbw b Kapil B" -> ("lbw", None, "Kapil B")
        "run out (Gautam P)" -> ("run out", "Gautam P", None)
        "st Keeper b Bowler" -> ("stumped", "Keeper", "Bowler")
        "c&b Brijesh K" -> ("caught and bowled", "Brijesh K", "Brijesh K")
        "not out" -> ("not out", None, None)
        "hit wicket b Bowler" -> ("hit wicket", None, "Bowler")
    """
    text = _clean_text(how_out_text)
    # Strip encoding artifacts (keeper/captain symbols)
    text = re.sub(r'[†�\u2020\ufffd]', '', text).strip()

    if text == "not out" or text == "":
        return ("not out", None, None)

    if text.startswith("did not bat"):
        return ("did not bat", None, None)

    # caught and bowled: "c&b Name"
    m = re.match(r"c&b\s+(.+)", text)
    if m:
        name = m.group(1).strip()
        return ("caught and bowled", name, name)

    # caught: "c Name b Name"
    m = re.match(r"c\s+(.+?)\s+b\s+(.+)", text)
    if m:
        return ("caught", m.group(1).strip(), m.group(2).strip())

    # stumped: "st Name b Name"
    m = re.match(r"st\s+(.+?)\s+b\s+(.+)", text)
    if m:
        return ("stumped", m.group(1).strip(), m.group(2).strip())

    # run out: "run out (Name)" or "run out (Name/Name)"
    m = re.match(r"run out\s*\((.+?)\)", text)
    if m:
        return ("run out", m.group(1).strip(), None)

    # lbw: "lbw b Name"
    m = re.match(r"lbw\s+b\s+(.+)", text)
    if m:
        return ("lbw", None, m.group(1).strip())

    # bowled: "b Name"
    m = re.match(r"b\s+(.+)", text)
    if m:
        return ("bowled", None, m.group(1).strip())

    # hit wicket: "hit wicket b Name"
    m = re.match(r"hit wicket\s+b\s+(.+)", text)
    if m:
        return ("hit wicket", None, m.group(1).strip())

    # retired hurt / retired out
    if "retired" in text.lower():
        return ("retired hurt", None, None)

    return (text, None, None)


def _parse_extras(text: str) -> Extras:
    """Parse extras string like '(b 0 lb 0 w 8 nb 1 )'."""
    extras = Extras()
    m = re.search(r"b\s+(\d+)", text)
    if m:
        extras.byes = int(m.group(1))
    m = re.search(r"lb\s+(\d+)", text)
    if m:
        extras.leg_byes = int(m.group(1))
    m = re.search(r"w\s+(\d+)", text)
    if m:
        extras.wides = int(m.group(1))
    m = re.search(r"nb\s+(\d+)", text)
    if m:
        extras.no_balls = int(m.group(1))
    extras.total = extras.byes + extras.leg_byes + extras.wides + extras.no_balls
    return extras


def _parse_bowling_extras(text: str) -> tuple[int, int]:
    """Parse bowling extras like '(2 w)', '(1 w1 nb)' -> (wides, no_balls)."""
    wides = 0
    no_balls = 0
    m = re.search(r"(\d+)\s*w", text)
    if m:
        wides = int(m.group(1))
    m = re.search(r"(\d+)\s*nb", text)
    if m:
        no_balls = int(m.group(1))
    return wides, no_balls


def scrape_scorecard(url: str) -> MatchData:
    """Scrape a CricClubs scorecard URL and return structured MatchData."""
    html = fetch_scorecard(url)
    soup = BeautifulSoup(html, "html.parser")
    match = MatchData()

    # --- Match info ---
    desc = soup.find("meta", attrs={"name": "description"})
    if desc:
        match.result = desc.get("content", "")

    # Team names from the score-top section
    team_names = []
    for span in soup.select(".teamName"):
        name = _clean_text(span.get_text())
        if name:
            team_names.append(name)
    if len(team_names) >= 2:
        match.team1 = team_names[0]
        match.team2 = team_names[1]

    # Date
    date_el = soup.select_one("h3.ms-league-name span")
    if date_el:
        match.date = _clean_text(date_el.get_text())

    # --- Parse batting and bowling tables ---
    tables = soup.find_all("tbody")

    batting_tables = []
    bowling_tables = []

    for table in tables:
        rows = table.find_all("tr")
        if not rows:
            continue

        # Detect if this is a batting or bowling table by checking content
        first_row_text = _clean_text(rows[0].get_text())

        # Batting tables have dismissal info like "c X b Y", "not out", "run out"
        is_batting = any(
            kw in first_row_text.lower()
            for kw in ["not out", " b ", "c&b", "run out", "lbw", "bowled"]
        )

        # Bowling tables have overs pattern like "4.0"
        is_bowling = bool(re.search(r"\d+\.\d+", first_row_text)) and not is_batting

        if is_batting:
            batting_tables.append(table)
        elif is_bowling:
            bowling_tables.append(table)

    # Parse batting tables
    parsed_battings = []
    for table in batting_tables:
        entries = []
        extras = Extras()
        total_runs = 0
        total_wickets = 0
        total_overs = "0"
        did_not_bat = []

        for row in table.find_all("tr"):
            cells = row.find_all(["th", "td"])
            texts = [_clean_text(c.get_text()) for c in cells]
            texts = [t for t in texts if t]

            if not texts:
                continue

            first = texts[0]

            # Extras row
            if first.lower().startswith("extras"):
                extras_text = " ".join(texts)
                extras = _parse_extras(extras_text)
                continue

            # Total row
            if first.lower().startswith("total"):
                total_text = " ".join(texts)
                m = re.search(r"(\d+)\s*wickets?", total_text)
                if m:
                    total_wickets = int(m.group(1))
                m = re.search(r"(\d+\.?\d*)\s*overs?", total_text)
                if m:
                    total_overs = m.group(1)
                # Total runs is usually the last number
                for t in reversed(texts):
                    if t.isdigit():
                        total_runs = int(t)
                        break
                continue

            # Did not bat row
            if "did not bat" in first.lower():
                dnb_text = " ".join(texts)
                # Extract player names after "Did not bat:"
                dnb_part = dnb_text.split("Did not bat:")[-1] if "Did not bat:" in dnb_text else dnb_text.split("did not bat:")[-1]
                names = [n.strip() for n in dnb_part.split(",") if n.strip()]
                did_not_bat.extend(names)
                continue

            # Regular batting entry - need at least name + how_out + runs
            # The CricClubs HTML has: name+howout combined, howout again, R, B, 4s, 6s, SR
            if len(texts) >= 3:
                # First cell contains "Name dismissal_info"
                # Second cell contains just "dismissal_info" (duplicate in hidden-phone)
                # Then R, B, 4s, 6s, SR
                full_text = texts[0]
                how_out_text = texts[1] if len(texts) > 1 else ""

                # Extract player name: everything before the dismissal info
                # The name is the part of texts[0] that isn't in texts[1]
                if how_out_text and how_out_text in full_text:
                    name = full_text.replace(how_out_text, "").strip()
                else:
                    name = full_text

                # Remove captain (*) and keeper (†) markers for clean name
                clean_name = re.sub(r'[*†�]', '', name).strip()

                how_out, fielder, bowler = _parse_dismissal(how_out_text)

                # Parse numeric fields
                runs = balls = fours = sixes = 0
                sr = 0.0
                numeric_texts = [t for t in texts[2:] if re.match(r"^\d+\.?\d*$", t)]
                if len(numeric_texts) >= 1:
                    runs = int(numeric_texts[0])
                if len(numeric_texts) >= 2:
                    balls = int(numeric_texts[1])
                if len(numeric_texts) >= 3:
                    fours = int(numeric_texts[2])
                if len(numeric_texts) >= 4:
                    sixes = int(numeric_texts[3])
                if len(numeric_texts) >= 5:
                    try:
                        sr = float(numeric_texts[4])
                    except ValueError:
                        pass

                entries.append(BattingEntry(
                    name=clean_name,
                    how_out=how_out,
                    fielder=fielder,
                    bowler=bowler,
                    runs=runs,
                    balls=balls,
                    fours=fours,
                    sixes=sixes,
                    strike_rate=sr,
                ))

        parsed_battings.append({
            "entries": entries,
            "extras": extras,
            "total_runs": total_runs,
            "total_wickets": total_wickets,
            "total_overs": total_overs,
            "did_not_bat": did_not_bat,
        })

    # Parse bowling tables
    # CricClubs bowling columns: Name, O, M, Dot, R, W, Econ, (extras like "2 w", "1 w1 nb")
    parsed_bowlings = []
    for table in bowling_tables:
        entries = []
        for row in table.find_all("tr"):
            cells = row.find_all(["th", "td"])
            texts = [_clean_text(c.get_text()) for c in cells]
            texts = [t for t in texts if t]

            if not texts or len(texts) < 5:
                continue

            name = re.sub(r'[*†�]', '', texts[0]).strip()

            overs = texts[1] if len(texts) > 1 else "0"
            maidens = int(texts[2]) if len(texts) > 2 else 0
            # texts[3] is Dot balls - we skip it
            runs = int(texts[4]) if len(texts) > 4 else 0
            wickets = int(texts[5]) if len(texts) > 5 else 0
            economy = 0.0
            if len(texts) > 6:
                try:
                    economy = float(texts[6])
                except ValueError:
                    pass

            # Parse wides/no_balls from the extras text at the end
            wides = 0
            no_balls = 0
            if len(texts) > 7:
                wides, no_balls = _parse_bowling_extras(texts[7])

            entries.append(BowlingEntry(
                name=name,
                overs=overs,
                maidens=maidens,
                no_balls=no_balls,
                wides=wides,
                runs=runs,
                wickets=wickets,
                economy=economy,
            ))

        parsed_bowlings.append(entries)

    # Assemble innings
    # First innings: team1 bats, team2 bowls
    # Second innings: team2 bats, team1 bowls
    if parsed_battings:
        bat = parsed_battings[0]
        match.first_innings = Innings(
            team_name=match.team1,
            batting=bat["entries"],
            bowling=parsed_bowlings[0] if parsed_bowlings else [],
            extras=bat["extras"],
            total_runs=bat["total_runs"],
            total_wickets=bat["total_wickets"],
            total_overs=bat["total_overs"],
            did_not_bat=bat["did_not_bat"],
        )

    if len(parsed_battings) > 1:
        bat = parsed_battings[1]
        match.second_innings = Innings(
            team_name=match.team2,
            batting=bat["entries"],
            bowling=parsed_bowlings[1] if len(parsed_bowlings) > 1 else [],
            extras=bat["extras"],
            total_runs=bat["total_runs"],
            total_wickets=bat["total_wickets"],
            total_overs=bat["total_overs"],
            did_not_bat=bat["did_not_bat"],
        )

    return match


if __name__ == "__main__":
    import sys
    import json

    url = sys.argv[1] if len(sys.argv) > 1 else (
        "https://www.cricclubs.com/ARCL/viewScorecard.do?matchId=12419&clubId=992"
    )
    data = scrape_scorecard(url)

    # Pretty print
    print(f"Match: {data.team1} vs {data.team2}")
    print(f"Date: {data.date}")
    print(f"Result: {data.result}")
    print()

    for label, innings in [("1st Innings", data.first_innings), ("2nd Innings", data.second_innings)]:
        print(f"=== {label}: {innings.team_name} ===")
        print(f"Total: {innings.total_runs}/{innings.total_wickets} ({innings.total_overs} overs)")
        print()
        print("Batting:")
        for b in innings.batting:
            print(f"  {b.name:<25} {b.how_out:<20} {b.runs:>3} ({b.balls}b) {b.fours}x4 {b.sixes}x6")
            if b.fielder:
                print(f"    Fielder: {b.fielder}")
            if b.bowler:
                print(f"    Bowler: {b.bowler}")
        print(f"  Extras: {innings.extras.total} (b:{innings.extras.byes} lb:{innings.extras.leg_byes} w:{innings.extras.wides} nb:{innings.extras.no_balls})")
        if innings.did_not_bat:
            print(f"  Did not bat: {', '.join(innings.did_not_bat)}")
        print()
        print("Bowling:")
        for b in innings.bowling:
            print(f"  {b.name:<25} {b.overs}ov {b.maidens}m {b.runs}r {b.wickets}w (nb:{b.no_balls} wd:{b.wides})")
        print()
