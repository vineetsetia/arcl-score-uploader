# ARCL Score Uploader

Automatically scrape cricket scorecard data from CricClubs and upload it to the ARCL website.

## Setup

### Prerequisites
- Python 3.11+
- Google Chrome browser installed
- ChromeDriver (auto-managed by Selenium 4.6+)

### Install

```bash
cd arcl-score-uploader
pip install -r requirements.txt
```

## Usage

### 1. Scrape Only (preview data before uploading)

```bash
python main.py "https://www.cricclubs.com/ARCL/viewScorecard.do?matchId=12419&clubId=992" --scrape-only
```

This will display the parsed scorecard:

```
============================================================
  Redmond Indians vs Royal Strikers
  07/26/2025
  Royal Strikers won by 6 Wickets
============================================================

--- 1st Innings: Redmond Indians ---
Batter                    How Out                  R   B  4s  6s
-----------------------------------------------------------------
Raul D                    c Vignesh S b Harshal K  9  15   0   0
Brijesh Kumar             bowled Aamin L          23  37   0   0
...
```

### 2. Save as JSON

```bash
python main.py "CRICCLUBS_URL" --scrape-only --output-json scorecard.json
```

### 3. Full Upload to ARCL

```bash
python main.py "CRICCLUBS_URL" \
  --arcl-url "https://www.arcl.org/Pages/UI/MatchScorecard.aspx?match_id=XXXXX&league_id=X&season_id=XX" \
  --username "your_arcl_username" \
  --password "your_arcl_password"
```

Add `--headless` to run without a visible browser window:

```bash
python main.py "CRICCLUBS_URL" --arcl-url "ARCL_URL" --username USER --password PASS --headless
```

> **Note:** The tool always saves as **draft**. You must log in to ARCL, verify the data, and click Submit yourself. The tool will never auto-submit.

## How Name Matching Works

Player names on CricClubs may differ from ARCL dropdown values. The tool uses fuzzy matching:

| Confidence | Action |
|---|---|
| >= 80% | Auto-matched, no action needed |
| 60-79% | Matched but flagged for review |
| < 60% | Not matched - scorecard saved as **draft** |

### When names don't match

The tool will:
1. Select the closest matching name from the ARCL dropdown (best guess)
2. Save the scorecard as **draft** instead of submitting
3. Print a report showing which names need manual correction

Example output:
```
============================================================
NAME MATCHING REPORT
============================================================

Matched Players:
----------------------------------------
  [OK] 'Kapil Batra' -> 'Kapil Batra' (100%)
  [OK] 'Gautam P' -> 'Gautam Patel' (85%)
  [REVIEW] 'Vignesh S' -> 'Vignesh Sharma' (72%)

Unmatched Players (MANUAL UPDATE REQUIRED):
----------------------------------------
  [MISSING] 'NewPlayer X' (best guess: 'Player Y')

WARNING: 1 player(s) could not be matched. Scorecard will be saved as DRAFT.
Please update these players manually in ARCL.
```

## Project Structure

```
arcl-score-uploader/
├── main.py            # CLI entry point
├── scraper.py         # CricClubs scorecard scraper
├── name_matcher.py    # Fuzzy player name matching
├── arcl_uploader.py   # ARCL form automation (Selenium)
├── models.py          # Data models
├── requirements.txt   # Python dependencies
├── SPEC.md            # Detailed specification
└── README.md          # This file
```

## Current Status

- **Scraper**: Fully functional - parses CricClubs scorecards
- **Name Matcher**: Fully functional - fuzzy matching with confidence scoring
- **ARCL Uploader**: Template ready - form element IDs need to be updated from the live ARCL scorecard entry form (only available on match day)

## Next Steps

1. On match day, capture the ARCL scorecard entry form HTML/screenshot
2. Update `arcl_uploader.py` with actual form element IDs
3. Test end-to-end with a real match
