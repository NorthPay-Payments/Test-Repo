"""One status vocabulary for every security check (S4.1 secret scan, S4.2 Bandit).

A check says what it saw; the verdict (S2.3) decides whether that blocks the change, using
each finding's severity or ``blocking`` flag. A check that did not run is never a pass
(contract section 5), so NOT_RUN and ERROR are kept apart from PASSED.
"""

PASSED = "passed"                  # the check ran and found nothing
FINDINGS = "findings"              # the check ran and found something
NOT_RUN = "not_run"                # the tool is missing or could not start; "error" names why
NOT_APPLICABLE = "not_applicable"  # nothing in scope, e.g. no Python file changed
ERROR = "error"                    # the check started, but its result cannot be trusted

STATUSES = frozenset({PASSED, FINDINGS, NOT_RUN, NOT_APPLICABLE, ERROR})
