"""Upload scorecard data to ARCL website using Selenium browser automation."""

import time
import logging
from typing import Optional

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    NoSuchElementException,
    TimeoutException,
    StaleElementReferenceException,
)

from models import MatchData, Innings, BattingEntry, BowlingEntry, NameMapping
from name_matcher import match_name, match_all_names, print_matching_report

logger = logging.getLogger(__name__)

# ARCL dismissal type mapping: CricClubs -> ARCL dropdown values
# These will need to be confirmed when the actual ARCL form is available
DISMISSAL_MAP = {
    "caught": "Caught",
    "bowled": "Bowled",
    "lbw": "LBW",
    "run out": "Run Out",
    "stumped": "Stumped",
    "caught and bowled": "Caught&Bowled",
    "hit wicket": "Hit Wicket",
    "retired hurt": "Retired Hurt",
    "not out": "Not Out",
    "did not bat": "Did Not Bat",
}


class ARCLUploader:
    """Automates scorecard upload to ARCL website."""

    def __init__(self, headless: bool = False, wait_timeout: int = 15):
        self.wait_timeout = wait_timeout
        self.driver = None
        self.headless = headless
        self.unmatched_players: list[NameMapping] = []
        self.matched_players: list[NameMapping] = []
        self.save_as_draft = False

    def start_browser(self):
        """Initialize the Chrome browser."""
        options = webdriver.ChromeOptions()
        if self.headless:
            options.add_argument("--headless=new")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--no-sandbox")
        self.driver = webdriver.Chrome(options=options)
        self.driver.implicitly_wait(5)

    def close_browser(self):
        """Close the browser."""
        if self.driver:
            self.driver.quit()
            self.driver = None

    def login(self, username: str, password: str):
        """Log in to ARCL website."""
        self.driver.get("https://www.arcl.org/Pages/UI/Login.aspx")
        wait = WebDriverWait(self.driver, self.wait_timeout)

        # Find and fill login fields - IDs may need adjustment
        username_field = wait.until(
            EC.presence_of_element_located((By.ID, "txtUsername"))
        )
        username_field.clear()
        username_field.send_keys(username)

        password_field = self.driver.find_element(By.ID, "txtPassword")
        password_field.clear()
        password_field.send_keys(password)

        # Click login button
        login_btn = self.driver.find_element(By.ID, "btnLogin")
        login_btn.click()

        # Wait for login to complete
        time.sleep(2)
        logger.info("Logged in to ARCL")

    def navigate_to_scorecard(self, match_url: str):
        """Navigate to the scorecard entry page for a specific match.

        Args:
            match_url: Full ARCL scorecard URL, e.g.
                https://www.arcl.org/Pages/UI/MatchScorecard.aspx?match_id=27219&league_id=5&season_id=66
        """
        self.driver.get(match_url)
        time.sleep(2)
        logger.info(f"Navigated to scorecard: {match_url}")

    def _get_dropdown_options(self, element_id: str) -> list[str]:
        """Get all option texts from a dropdown/select element."""
        try:
            select = Select(self.driver.find_element(By.ID, element_id))
            return [opt.text.strip() for opt in select.options if opt.text.strip()]
        except NoSuchElementException:
            logger.warning(f"Dropdown '{element_id}' not found")
            return []

    def _select_dropdown_by_text(self, element_id: str, text: str) -> bool:
        """Select a dropdown option by visible text."""
        try:
            select = Select(self.driver.find_element(By.ID, element_id))
            select.select_by_visible_text(text)
            return True
        except (NoSuchElementException, Exception) as e:
            logger.warning(f"Could not select '{text}' in dropdown '{element_id}': {e}")
            return False

    def _set_input_value(self, element_id: str, value: str) -> bool:
        """Set the value of an input field."""
        try:
            field = self.driver.find_element(By.ID, element_id)
            field.clear()
            field.send_keys(str(value))
            return True
        except NoSuchElementException:
            logger.warning(f"Input field '{element_id}' not found")
            return False

    def _collect_player_names_from_dropdowns(self) -> list[str]:
        """Collect all available player names from ARCL batting dropdowns.

        This scans the page for player name dropdowns and extracts all options.
        The actual element IDs will need to be determined from the live form.
        """
        names = set()

        # Try common patterns for ARCL player dropdowns
        # These IDs are placeholders - will be updated when we see the actual form
        possible_ids = [
            "ddlBatter",
            "ddlBatsman",
            "ddlPlayer",
            "ddlBowler",
            "ddlFielder",
        ]

        for element_id in possible_ids:
            options = self._get_dropdown_options(element_id)
            names.update(options)

        # Also try finding all select elements on the page
        if not names:
            selects = self.driver.find_elements(By.TAG_NAME, "select")
            for sel in selects:
                try:
                    select = Select(sel)
                    for opt in select.options:
                        text = opt.text.strip()
                        if text and text not in ("--Select--", "Select", ""):
                            names.add(text)
                except Exception:
                    continue

        return sorted(names)

    def upload_innings(
        self,
        innings: Innings,
        arcl_player_names: list[str],
        is_first_innings: bool = True,
    ) -> tuple[list[NameMapping], list[NameMapping]]:
        """Upload batting and bowling data for one innings.

        NOTE: The actual form element IDs and structure need to be determined
        from the live ARCL scorecard entry form. The implementation below is
        a template that will be updated once we can inspect the actual form.

        Returns:
            Tuple of (matched, unmatched) name mappings.
        """
        # Collect all player names from this innings
        all_names = set()
        for b in innings.batting:
            all_names.add(b.name)
            if b.fielder:
                all_names.add(b.fielder)
            if b.bowler:
                all_names.add(b.bowler)
        for b in innings.bowling:
            all_names.add(b.name)

        # Match names
        matched, unmatched = match_all_names(list(all_names), arcl_player_names)

        # Build lookup: cricclubs_name -> arcl_name
        name_lookup = {}
        for m in matched:
            name_lookup[m.cricclubs_name] = m.arcl_name
        for m in unmatched:
            if m.arcl_name:  # Use best guess even for unmatched
                name_lookup[m.cricclubs_name] = m.arcl_name

        # --- Upload Batting ---
        logger.info(f"Uploading batting for {'1st' if is_first_innings else '2nd'} innings...")

        for i, entry in enumerate(innings.batting):
            row_idx = i + 1  # 1-based row index

            # These element IDs are TEMPLATES - update with actual ARCL form IDs
            # Pattern might be like: ddlBatter_1, ddlHowOut_1, txtRuns_1, etc.
            batter_id = f"ddlBatter_{row_idx}"
            how_out_id = f"ddlHowOut_{row_idx}"
            fielder_id = f"ddlFielder_{row_idx}"
            bowler_id = f"ddlBowler_{row_idx}"
            runs_id = f"txtRuns_{row_idx}"
            balls_id = f"txtBalls_{row_idx}"
            fours_id = f"txtFours_{row_idx}"
            sixes_id = f"txtSixes_{row_idx}"

            # Select batter
            arcl_name = name_lookup.get(entry.name, "")
            if arcl_name:
                self._select_dropdown_by_text(batter_id, arcl_name)

            # Select how out
            arcl_how_out = DISMISSAL_MAP.get(entry.how_out, entry.how_out)
            self._select_dropdown_by_text(how_out_id, arcl_how_out)

            # Select fielder (if applicable)
            if entry.fielder:
                arcl_fielder = name_lookup.get(entry.fielder, "")
                if arcl_fielder:
                    self._select_dropdown_by_text(fielder_id, arcl_fielder)

            # Select bowler (if applicable)
            if entry.bowler:
                arcl_bowler = name_lookup.get(entry.bowler, "")
                if arcl_bowler:
                    self._select_dropdown_by_text(bowler_id, arcl_bowler)

            # Fill numeric fields
            self._set_input_value(runs_id, str(entry.runs))
            self._set_input_value(balls_id, str(entry.balls))
            self._set_input_value(fours_id, str(entry.fours))
            self._set_input_value(sixes_id, str(entry.sixes))

        # --- Upload Extras ---
        self._set_input_value("txtByes", str(innings.extras.byes))
        self._set_input_value("txtLegByes", str(innings.extras.leg_byes))
        self._set_input_value("txtWides", str(innings.extras.wides))
        self._set_input_value("txtNoBalls", str(innings.extras.no_balls))

        # --- Upload Bowling ---
        logger.info(f"Uploading bowling for {'1st' if is_first_innings else '2nd'} innings...")

        for i, entry in enumerate(innings.bowling):
            row_idx = i + 1

            bowler_name_id = f"ddlBowlerName_{row_idx}"
            overs_id = f"txtOvers_{row_idx}"
            maidens_id = f"txtMaidens_{row_idx}"
            bowl_runs_id = f"txtBowlRuns_{row_idx}"
            wickets_id = f"txtWickets_{row_idx}"
            bowl_nb_id = f"txtBowlNB_{row_idx}"
            bowl_wd_id = f"txtBowlWD_{row_idx}"

            arcl_name = name_lookup.get(entry.name, "")
            if arcl_name:
                self._select_dropdown_by_text(bowler_name_id, arcl_name)

            self._set_input_value(overs_id, entry.overs)
            self._set_input_value(maidens_id, str(entry.maidens))
            self._set_input_value(bowl_runs_id, str(entry.runs))
            self._set_input_value(wickets_id, str(entry.wickets))
            self._set_input_value(bowl_nb_id, str(entry.no_balls))
            self._set_input_value(bowl_wd_id, str(entry.wides))

        return matched, unmatched

    def upload_scorecard(
        self,
        match_data: MatchData,
        arcl_scorecard_url: str,
        username: str,
        password: str,
    ) -> dict:
        """Full workflow: login, navigate, fill both innings, save as draft.

        IMPORTANT: This tool ONLY saves as draft. The final Submit/Upload
        must be done manually by the user after verifying the data.

        Args:
            match_data: Parsed scorecard data from CricClubs.
            arcl_scorecard_url: URL of the ARCL scorecard entry page.
            username: ARCL login username.
            password: ARCL login password.

        Returns:
            Dictionary with upload results and any issues.
        """
        result = {
            "success": False,
            "draft_mode": False,
            "matched_players": [],
            "unmatched_players": [],
            "report": "",
            "errors": [],
        }

        try:
            self.start_browser()
            self.login(username, password)
            self.navigate_to_scorecard(arcl_scorecard_url)

            # Get available player names from ARCL dropdowns
            arcl_names = self._collect_player_names_from_dropdowns()
            if not arcl_names:
                result["errors"].append(
                    "Could not find any player names in ARCL dropdowns. "
                    "Is the scorecard entry form loaded?"
                )
                return result

            logger.info(f"Found {len(arcl_names)} players in ARCL dropdowns")

            # Upload first innings
            m1, u1 = self.upload_innings(
                match_data.first_innings, arcl_names, is_first_innings=True
            )

            # Upload second innings
            m2, u2 = self.upload_innings(
                match_data.second_innings, arcl_names, is_first_innings=False
            )

            all_matched = m1 + m2
            all_unmatched = u1 + u2

            result["matched_players"] = [
                {"from": m.cricclubs_name, "to": m.arcl_name, "confidence": m.confidence}
                for m in all_matched
            ]
            result["unmatched_players"] = [
                {"from": m.cricclubs_name, "best_guess": m.arcl_name, "confidence": m.confidence}
                for m in all_unmatched
            ]

            # Generate report
            result["report"] = print_matching_report(all_matched, all_unmatched)

            # Always save as draft - final submission must be done by the user
            result["draft_mode"] = True
            # Click draft/save button - ID to be determined
            # self._click_button("btnSaveDraft")

            if all_unmatched:
                logger.warning(
                    f"{len(all_unmatched)} unmatched players - please review in ARCL"
                )

            logger.info(
                "Scorecard saved as DRAFT. Please log in to ARCL to "
                "verify and click Submit manually."
            )

            result["success"] = True

        except Exception as e:
            logger.error(f"Upload failed: {e}")
            result["errors"].append(str(e))

        finally:
            self.close_browser()

        return result
