"""ARCL Score Uploader - Main entry point.

Scrapes a CricClubs scorecard and uploads it to an ARCL scorecard form.
"""

import argparse
import json
import logging
import sys

from scraper import scrape_scorecard
from name_matcher import print_matching_report
from arcl_uploader import ARCLUploader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Scrape CricClubs scorecard and upload to ARCL",
    )
    parser.add_argument(
        "cricclubs_url",
        help="CricClubs scorecard URL to scrape",
    )
    parser.add_argument(
        "--arcl-url",
        help="ARCL scorecard entry URL to upload to",
    )
    parser.add_argument(
        "--username",
        help="ARCL login username",
    )
    parser.add_argument(
        "--password",
        help="ARCL login password",
    )
    parser.add_argument(
        "--scrape-only",
        action="store_true",
        help="Only scrape CricClubs data, don't upload to ARCL",
    )
    parser.add_argument(
        "--output-json",
        help="Save scraped data to a JSON file",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run browser in headless mode",
    )
    return parser.parse_args()


def match_data_to_dict(match_data) -> dict:
    """Convert MatchData to a JSON-serializable dict."""
    def batting_to_dict(b):
        return {
            "name": b.name,
            "how_out": b.how_out,
            "fielder": b.fielder,
            "bowler": b.bowler,
            "runs": b.runs,
            "balls": b.balls,
            "fours": b.fours,
            "sixes": b.sixes,
            "strike_rate": b.strike_rate,
        }

    def bowling_to_dict(b):
        return {
            "name": b.name,
            "overs": b.overs,
            "maidens": b.maidens,
            "no_balls": b.no_balls,
            "wides": b.wides,
            "runs": b.runs,
            "wickets": b.wickets,
            "economy": b.economy,
        }

    def innings_to_dict(inn):
        return {
            "team_name": inn.team_name,
            "batting": [batting_to_dict(b) for b in inn.batting],
            "bowling": [bowling_to_dict(b) for b in inn.bowling],
            "extras": {
                "byes": inn.extras.byes,
                "leg_byes": inn.extras.leg_byes,
                "wides": inn.extras.wides,
                "no_balls": inn.extras.no_balls,
                "total": inn.extras.total,
            },
            "total_runs": inn.total_runs,
            "total_wickets": inn.total_wickets,
            "total_overs": inn.total_overs,
            "did_not_bat": inn.did_not_bat,
        }

    return {
        "team1": match_data.team1,
        "team2": match_data.team2,
        "date": match_data.date,
        "venue": match_data.venue,
        "result": match_data.result,
        "first_innings": innings_to_dict(match_data.first_innings),
        "second_innings": innings_to_dict(match_data.second_innings),
    }


def print_scorecard(match_data):
    """Print a formatted scorecard to console."""
    print(f"\n{'='*60}")
    print(f"  {match_data.team1} vs {match_data.team2}")
    print(f"  {match_data.date}")
    print(f"  {match_data.result}")
    print(f"{'='*60}\n")

    for label, innings in [
        ("1st Innings", match_data.first_innings),
        ("2nd Innings", match_data.second_innings),
    ]:
        if not innings.batting:
            continue

        print(f"--- {label}: {innings.team_name} ---")
        print(f"{'Batter':<25} {'How Out':<22} {'R':>3} {'B':>3} {'4s':>3} {'6s':>3}")
        print("-" * 65)

        for b in innings.batting:
            how_out_display = b.how_out
            if b.fielder and b.bowler and b.how_out == "caught":
                how_out_display = f"c {b.fielder} b {b.bowler}"
            elif b.bowler and b.how_out in ("bowled", "lbw"):
                how_out_display = f"{b.how_out} {b.bowler}"
            elif b.fielder and b.how_out == "run out":
                how_out_display = f"run out ({b.fielder})"
            elif b.how_out == "caught and bowled" and b.bowler:
                how_out_display = f"c&b {b.bowler}"

            print(f"{b.name:<25} {how_out_display:<22} {b.runs:>3} {b.balls:>3} {b.fours:>3} {b.sixes:>3}")

        e = innings.extras
        print(f"{'Extras':<25} {'':22} {e.total:>3}  (b:{e.byes} lb:{e.leg_byes} w:{e.wides} nb:{e.no_balls})")
        print("-" * 65)
        print(f"{'TOTAL':<25} {innings.total_wickets} wkts, {innings.total_overs} ov  {innings.total_runs:>3}")

        if innings.did_not_bat:
            print(f"\nDid not bat: {', '.join(innings.did_not_bat)}")

        print(f"\n{'Bowler':<25} {'O':>4} {'M':>3} {'R':>3} {'W':>3} {'NB':>3} {'WD':>3}")
        print("-" * 50)
        for b in innings.bowling:
            print(f"{b.name:<25} {b.overs:>4} {b.maidens:>3} {b.runs:>3} {b.wickets:>3} {b.no_balls:>3} {b.wides:>3}")
        print()


def main():
    args = parse_args()

    # Step 1: Scrape CricClubs scorecard
    logger.info(f"Scraping CricClubs scorecard: {args.cricclubs_url}")
    try:
        match_data = scrape_scorecard(args.cricclubs_url)
    except Exception as e:
        logger.error(f"Failed to scrape scorecard: {e}")
        sys.exit(1)

    # Display scraped data
    print_scorecard(match_data)

    # Save to JSON if requested
    if args.output_json:
        data_dict = match_data_to_dict(match_data)
        with open(args.output_json, "w") as f:
            json.dump(data_dict, f, indent=2)
        logger.info(f"Saved scraped data to {args.output_json}")

    # Stop here if scrape-only mode
    if args.scrape_only:
        logger.info("Scrape-only mode - done.")
        return

    # Step 2: Upload to ARCL
    if not args.arcl_url:
        logger.error("--arcl-url is required for upload mode")
        sys.exit(1)
    if not args.username or not args.password:
        logger.error("--username and --password are required for upload mode")
        sys.exit(1)

    uploader = ARCLUploader(headless=args.headless)
    result = uploader.upload_scorecard(
        match_data=match_data,
        arcl_scorecard_url=args.arcl_url,
        username=args.username,
        password=args.password,
    )

    # Print results
    print(result["report"])

    if result["draft_mode"]:
        print("\nScorecard saved as DRAFT.")
        print("Please log in to ARCL to verify the data and click Submit manually.")
        if result["unmatched_players"]:
            print("\nThe following players need manual correction:")
            for p in result["unmatched_players"]:
                best = f" (selected: '{p['best_guess']}')" if p["best_guess"] else ""
                print(f"  - {p['from']}{best}")

    if result["errors"]:
        print("\nErrors:")
        for err in result["errors"]:
            print(f"  - {err}")

    sys.exit(0 if result["success"] else 1)


if __name__ == "__main__":
    main()
