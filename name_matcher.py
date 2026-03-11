"""Fuzzy name matching between CricClubs and ARCL player names."""

from thefuzz import fuzz, process

from models import NameMapping

# Minimum score to consider a match confident
HIGH_CONFIDENCE_THRESHOLD = 80
LOW_CONFIDENCE_THRESHOLD = 60


def normalize_name(name: str) -> str:
    """Normalize a player name for comparison."""
    import re
    # Remove captain/keeper markers
    name = re.sub(r'[*†�]', '', name)
    # Remove extra whitespace
    name = " ".join(name.split())
    return name.strip()


def match_name(cricclubs_name: str, arcl_names: list[str]) -> NameMapping:
    """Match a CricClubs player name to the closest ARCL dropdown name.

    Args:
        cricclubs_name: Player name from CricClubs scorecard.
        arcl_names: List of available player names from ARCL dropdown.

    Returns:
        NameMapping with match details and confidence score.
    """
    mapping = NameMapping(cricclubs_name=cricclubs_name)
    normalized = normalize_name(cricclubs_name)

    if not arcl_names:
        mapping.message = f"No ARCL names available to match '{cricclubs_name}'"
        return mapping

    # Try exact match first
    for arcl_name in arcl_names:
        if normalize_name(arcl_name).lower() == normalized.lower():
            mapping.arcl_name = arcl_name
            mapping.confidence = 100.0
            mapping.matched = True
            mapping.message = "Exact match"
            return mapping

    # Fuzzy match using token_sort_ratio (handles name order differences)
    # e.g. "Kapil Batra" vs "Batra Kapil"
    best_match, score = process.extractOne(
        normalized,
        [normalize_name(n) for n in arcl_names],
        scorer=fuzz.token_sort_ratio,
    )

    # Find the original ARCL name for the best match
    for arcl_name in arcl_names:
        if normalize_name(arcl_name) == best_match:
            mapping.arcl_name = arcl_name
            break

    mapping.confidence = float(score)

    if score >= HIGH_CONFIDENCE_THRESHOLD:
        mapping.matched = True
        mapping.message = f"High confidence match ({score}%)"
    elif score >= LOW_CONFIDENCE_THRESHOLD:
        mapping.matched = True
        mapping.message = f"Low confidence match ({score}%) - REVIEW NEEDED"
    else:
        mapping.matched = False
        mapping.message = (
            f"No confident match found. Best guess: '{mapping.arcl_name}' ({score}%) - "
            f"MANUAL UPDATE REQUIRED"
        )

    return mapping


def match_all_names(
    cricclubs_names: list[str],
    arcl_names: list[str],
) -> tuple[list[NameMapping], list[NameMapping]]:
    """Match all CricClubs names to ARCL names.

    Returns:
        Tuple of (matched_names, unmatched_names) mappings.
    """
    matched = []
    unmatched = []
    used_arcl_names = set()

    for cc_name in cricclubs_names:
        mapping = match_name(cc_name, [n for n in arcl_names if n not in used_arcl_names])

        if mapping.matched and mapping.arcl_name:
            used_arcl_names.add(mapping.arcl_name)
            matched.append(mapping)
        else:
            unmatched.append(mapping)

    return matched, unmatched


def print_matching_report(
    matched: list[NameMapping],
    unmatched: list[NameMapping],
) -> str:
    """Generate a human-readable report of name matching results."""
    lines = []
    lines.append("=" * 60)
    lines.append("NAME MATCHING REPORT")
    lines.append("=" * 60)

    if matched:
        lines.append("\nMatched Players:")
        lines.append("-" * 40)
        for m in matched:
            status = "OK" if m.confidence >= HIGH_CONFIDENCE_THRESHOLD else "REVIEW"
            lines.append(
                f"  [{status}] '{m.cricclubs_name}' -> '{m.arcl_name}' "
                f"({m.confidence:.0f}%)"
            )

    if unmatched:
        lines.append("\nUnmatched Players (MANUAL UPDATE REQUIRED):")
        lines.append("-" * 40)
        for m in unmatched:
            best = f" (best guess: '{m.arcl_name}')" if m.arcl_name else ""
            lines.append(f"  [MISSING] '{m.cricclubs_name}'{best}")

    lines.append("")

    if unmatched:
        lines.append(
            f"WARNING: {len(unmatched)} player(s) could not be matched. "
            f"Scorecard will be saved as DRAFT. "
            f"Please update these players manually in ARCL."
        )
    else:
        lines.append("All players matched successfully!")

    report = "\n".join(lines)
    return report
