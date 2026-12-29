"""Custom errors for bad portfolio inputs.

Each one is a ValueError, because the user gave a value we cannot use.
"""


class NegativeInvestmentError(ValueError):
    """Raised when the monthly SIP amount is zero or negative."""


class InvalidHorizonError(ValueError):
    """Raised when the horizon is not a whole number from 5 to 25 years."""


class AllocationMismatchError(ValueError):
    """Raised when a share is not above 0 or the shares do not add up to 100%."""


class InvalidInputError(ValueError):
    """Raised when any other input is not a number or is outside its limits."""
