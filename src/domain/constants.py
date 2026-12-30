import re
from typing import Final


class CoupleDefaults:
    EXPECTED_PERSON_COUNT: Final = 2


class SplitDefaults:
    DEFAULT_PAYER_PERCENTAGE: Final = 50
    MAX_PAYER_PERCENTAGE: Final = 100


# The Monarch tags the import reads: a split row (`s<payer percent>` sets
# the split), a household row, and a settlement payment.
SHARED_TAGS: Final = frozenset({"shared", "split"})
SPLIT_TAG_PATTERN: Final = re.compile(r"^s(\d{1,3})$")
HOUSEHOLD_TAG: Final = "household"
SETTLEMENT_TAG: Final = "settlement"
# An advance: a personal row that the joint account should pay for
# (src/domain/advances.py). It wins over every split tag on the row.
ADVANCE_TAG: Final = "joint"

# Tags that are never treated as person names during spotted detection.
RESERVED_TAGS: Final = SHARED_TAGS | {HOUSEHOLD_TAG, SETTLEMENT_TAG, ADVANCE_TAG}


# Namespaces of the labels (namespaced tags, see src/domain/tags.py) that
# couplefins reads.
# A joint row's budget line.
LINE_TAG_PREFIX: Final = "line:"
# The pot of a joint deposit, payment, or pot-to-pot transfer leg.
POT_TAG_PREFIX: Final = "pot:"
# Where a joint deposit's money came from: a gift to the depositor when
# tagged `source:gift`, else the depositor's own money.
SOURCE_TAG_PREFIX: Final = "source:"
SOURCE_GIFT: Final = "gift"
# The kind of contribution a row is toward the owners' shares in their home
# (src/domain/capital.py).
SHARE_TAG_PREFIX: Final = "share:"
# The loan a payment row pays (src/domain/loans.py): `loan:<slug>`.
LOAN_TAG_PREFIX: Final = "loan:"
# The person whose advances a joint row repays (src/domain/advances.py):
# `repays:<name>`.
REPAYS_TAG_PREFIX: Final = "repays:"
# The plan model's area a payment pays toward (rule 4: one area per payment).
AREA_TAG_PREFIX: Final = "area:"
# A hand-entered contribution (one that passed through no imported account):
# the account it lands in unless the owners name another, and its category.
DEFAULT_MANUAL_ACCOUNT: Final = "Escrow"
HOUSE_CONTRIBUTION_CATEGORY: Final = "House contribution"
# The pot of a joint row that carries no pot tag. Capitalized, so no `pot:`
# tag (tags are stored lowercased) can name it.
UNASSIGNED_POT: Final = "Unassigned"


# Group label for transactions whose category is unmapped (group_id is None).
UNCATEGORIZED_GROUP_NAME: Final = "Uncategorized"


# Tag stamped on exported adjustment rows (see src/domain/export/csv_renderer.py).
# Adjustments are imported into Monarch and come back in the next export —
# the parser skips rows carrying this tag so derived data never re-ingests.
ADJUSTMENT_TAG: Final = "couplefins-adjustment"
