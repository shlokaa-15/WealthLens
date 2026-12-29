"""Custom errors for bad portfolio inputs.

Each one is a ValueError, because the user gave a value we cannot use.
"""


class NegativeInvestmentError(ValueError):
    """Raised when the monthly SIP amount is negative."""


class InvalidHorizonError(ValueError):
    """Raised when the horizon is not between 5 and 25 years."""


class AllocationMismatchError(ValueError):
    """Raised when the fund allocations do not add up to 100%."""
