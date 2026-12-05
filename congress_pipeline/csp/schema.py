"""Output schema. Extends the Cuban Missile Crisis FRUS pilot tables
(cmc_frus_lawmaker_positions.csv / cmc_frus_sentiment_log.csv) with crisis
and member keys and a source column, so all source families stack."""

POSITION_COLS = [
    # keys
    "crisno", "crisname", "icpsr", "bioguide_id",
    # pilot columns
    "lawmaker", "party", "state", "chamber", "date",
    "stance", "position_category", "contact_type", "quote", "summary",
    "uncertain", "uncertainty_note",
    # provenance (pilot's vol/doc/doc_title/url generalised)
    "source_family", "source_id", "source_title", "url", "quote_verified",
    "match_method",
]

SENTIMENT_COLS = [
    "crisno", "crisname", "date", "anticipated_or_actual", "direction",
    "speakers", "lawmakers_discussed", "lawmaker_icpsrs",
    "summary", "quote", "uncertain", "uncertainty_note",
    "source_family", "source_id", "source_title", "url", "quote_verified",
]

# position_category values. The first block is the pilot's; the rest are
# added for votes and bills, which carry a behavioural rather than a
# stated position.
POSITION_CATEGORIES = [
    "favors_stronger_force", "favors_force_as_taken", "favors_force_conditional",
    "supports_admin_unspecified", "critical_admin_too_weak",
    "opposes_force_prefers_diplomacy", "no_clear_position",
    # added beyond the pilot (post-1973 debates are often about limits and
    # War Powers procedure rather than force itself)
    "opposes_force_favors_withdrawal", "favors_limits_on_force", "procedural_war_powers",
    "voted_for_force", "voted_against_force", "abstained",
    "sponsored_pro_force", "sponsored_restrict_force", "cosponsored_pro_force",
    "cosponsored_restrict_force", "sponsored_unclear",
]

SOURCE_FAMILIES = ["frus", "rollcall", "bill", "hearing", "newspaper", "cq"]

DIRECTIONS = ["pressure_for_more_force", "pressure_for_restraint",
              "support_for_admin", "mixed", "unclear"]

# Coarse stance used across all sources (matches the pilot's recode):
# hawk / supports_admin / dove / unclear. Fine category stays alongside.
STANCES = ["hawk", "supports_admin", "dove", "unclear"]
CATEGORY_TO_STANCE = {
    "favors_stronger_force": "hawk", "critical_admin_too_weak": "hawk",
    "favors_force_as_taken": "supports_admin", "supports_admin_unspecified": "supports_admin",
    "favors_force_conditional": "supports_admin",
    "opposes_force_prefers_diplomacy": "dove", "opposes_force_favors_withdrawal": "dove",
    "favors_limits_on_force": "dove",
    "procedural_war_powers": "unclear", "no_clear_position": "unclear", "abstained": "unclear",
    "sponsored_pro_force": "unclear", "cosponsored_pro_force": "unclear",
    "sponsored_restrict_force": "dove", "cosponsored_restrict_force": "dove",
    "sponsored_unclear": "unclear",
    # voted_for_force / voted_against_force are set per vote in votes.py
}
