# ARCL Score Uploader - Specification

## Overview

A tool that scrapes cricket match scorecard data from CricClubs and uploads it to the ARCL (American Recreational Cricket League) website scorecard entry form.

## Problem

After each match, team captains need to manually enter scorecard data into the ARCL website. The same data already exists on CricClubs. This tool automates the transfer.

## Data Flow

```
CricClubs Scorecard URL
        |
        v
  [1. Scraper]  --- requests + BeautifulSoup
        |
        v
  Structured MatchData (Python dataclass)
        |
        v
  [2. Name Matcher]  --- thefuzz (fuzzy string matching)
        |
        v
  Mapped player names (CricClubs -> ARCL dropdown values)
        |
        v
  [3. ARCL Uploader]  --- Selenium browser automation
        |
        v
  ARCL Scorecard Form (filled & submitted or saved as draft)
```

## Components

### 1. Scraper (`scraper.py`)

**Input:** CricClubs scorecard URL
**Output:** `MatchData` object

Extracts from CricClubs HTML:
- Match info (teams, date, result)
- First innings batting (name, dismissal, fielder, bowler, runs, balls, 4s, 6s)
- First innings bowling (name, overs, maidens, runs, wickets, no balls, wides)
- First innings extras (byes, leg byes, wides, no balls)
- Second innings (same structure)
- Did not bat list
- Fall of wickets

**Dismissal parsing** handles all types:
| CricClubs Format | Parsed As |
|---|---|
| `c Fielder b Bowler` | caught, fielder=Fielder, bowler=Bowler |
| `b Bowler` | bowled, bowler=Bowler |
| `lbw b Bowler` | lbw, bowler=Bowler |
| `run out (Fielder)` | run out, fielder=Fielder |
| `st Keeper b Bowler` | stumped, fielder=Keeper, bowler=Bowler |
| `c&b Bowler` | caught and bowled, fielder=bowler=Bowler |
| `hit wicket b Bowler` | hit wicket, bowler=Bowler |
| `not out` | not out |

### 2. Name Matcher (`name_matcher.py`)

**Input:** List of CricClubs names + list of ARCL dropdown names
**Output:** Mapping with confidence scores

Matching strategy:
1. **Exact match** (100%) - case-insensitive
2. **Fuzzy match** using `token_sort_ratio` from thefuzz library
   - Handles name order differences (e.g., "Kapil Batra" vs "Batra Kapil")
   - Handles abbreviations (e.g., "Gautam P" vs "Gautam Patel")
3. **Confidence thresholds:**
   - >= 80%: High confidence, auto-matched
   - 60-79%: Low confidence, matched but flagged for review
   - < 60%: Unmatched, requires manual update

**When names don't match:**
- The best guess is still selected in the dropdown (if any)
- The scorecard is saved as **draft** (not submitted)
- A report lists which CricClubs names were substituted with which ARCL names
- User is prompted to manually fix unmatched names in ARCL

### 3. ARCL Uploader (`arcl_uploader.py`)

**Input:** `MatchData` + ARCL credentials + ARCL scorecard URL
**Output:** Filled ARCL scorecard form

Uses Selenium to:
1. Log in to ARCL
2. Navigate to the scorecard entry page
3. Read all player names from ARCL dropdowns
4. Run name matching
5. Fill batting entries (batter, how out, fielder, bowler, runs, balls, 4s, 6s)
6. Fill extras (byes, leg byes, wides, no balls)
7. Fill bowling entries (bowler, overs, maidens, runs, wickets, no balls, wides)
8. Save as draft (if unmatched players) or submit

**NOTE:** The ARCL form element IDs in the uploader are placeholders. They need to be updated once we can inspect the actual scorecard entry form (available on match day). The current IDs follow a pattern like `ddlBatter_1`, `txtRuns_1`, etc.

### 4. Main CLI (`main.py`)

Two modes:
- **Scrape only:** Parse CricClubs URL, display scorecard, optionally save as JSON
- **Full upload:** Scrape + upload to ARCL

## Data Model (`models.py`)

```
MatchData
├── team1, team2, date, venue, result
├── first_innings: Innings
│   ├── team_name
│   ├── batting: [BattingEntry]
│   │   └── name, how_out, fielder, bowler, runs, balls, fours, sixes
│   ├── bowling: [BowlingEntry]
│   │   └── name, overs, maidens, no_balls, wides, runs, wickets
│   ├── extras: Extras
│   │   └── byes, leg_byes, wides, no_balls, total
│   ├── total_runs, total_wickets, total_overs
│   └── did_not_bat: [str]
└── second_innings: Innings (same structure)
```

## Known Limitations / TODOs

1. **ARCL form element IDs are placeholders** - Must be updated from the live entry form on match day. Need a screenshot or HTML dump of the actual form.
2. **Login flow** - ARCL login page element IDs need verification.
3. **ASP.NET ViewState** - ARCL uses ASP.NET which has ViewState/EventValidation. Selenium handles this since it runs a real browser, but direct HTTP POST would need to manage these.
4. **CricClubs anti-scraping** - CricClubs uses Cloudflare protection. We use `cloudscraper` to bypass it.
5. **Special characters in names** - CricClubs sometimes has encoding issues (e.g., `†` for keeper symbol shows as `�`). We strip these.
6. **Multiple innings formats** - Currently handles standard 2-innings matches. May need adjustment for abandoned/no-result matches.
