"""The words a claim's `status` and `authority` fields can hold, defined once."""

CURRENT, STALE, BROKEN, CONFLICT, PROPOSED, RETIRED = (
    "current", "stale", "broken", "conflict", "proposed", "retired")
OBSERVED, INTENDED = "observed", "intended"

CHECKED_STATUSES = {CURRENT, STALE, BROKEN, CONFLICT}
FINDING_STATUSES = {STALE, BROKEN, CONFLICT}
