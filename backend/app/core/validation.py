"""Input rules shared by every request body.

Kept deliberately loose: any language and, except in group names, any punctuation is allowed. Otherwise only
input that cannot mean anything (control characters, symbol-only names) or cannot be true (year 1 or 9999)
is refused.
"""

import re
import unicodedata
from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ValidationInfo, field_validator

FIRST_YEAR, LAST_YEAR = 1900, 2100


def no_control_characters(value: str) -> str:
    """Tabs and new lines are text. A null byte or other control code is not, and the database refuses it."""
    if any(unicodedata.category(c) in ("Cc", "Cs") and c not in "\n\r\t" for c in value):
        raise ValueError("Remove unusual control characters")
    return value


def labelled(value: str) -> str:
    """For names and titles: at least one letter or number, so '...' or blank look-alikes are refused."""
    if not any(c.isalnum() for c in value):
        raise ValueError("Enter at least one letter or number")
    return value


def worded(value: str) -> str:
    """For people, places, vendors and written reasons: digits or symbols alone are not enough."""
    if not any(c.isalpha() for c in value):
        raise ValueError("Include at least one letter")
    return value


# Letters that draw nothing, so a name made of them would look empty.
INVISIBLE_LETTERS = frozenset("\u115f\u1160\u3164\uffa0")


def group_name(value: str) -> str:
    """Letters in any script, numbers and single-byte spaces, with at least one letter.

    Accents and vowel signs count only when they follow a letter. The web form applies the same rule
    (features/groups/validation/group.schema.ts); keep the two together.
    """
    after_letter = has_letter = False
    for c in value:
        if c.isalpha() and c not in INVISIBLE_LETTERS:
            after_letter = has_letter = True
        elif after_letter and unicodedata.category(c) in ("Mn", "Mc") and "VARIATION SELECTOR" not in unicodedata.name(c, ""):
            continue
        elif c == " " or c.isdecimal():
            after_letter = False
        else:
            raise ValueError("Use only letters, numbers and spaces")
    if not has_letter:
        raise ValueError("Include at least one letter")
    return value


def phone_number(value: str | None) -> str | None:
    if not value:
        return None
    if not re.fullmatch(r"\+?[0-9 ().-]+", value) or sum(c.isdigit() for c in value) < 7:
        raise ValueError("Enter a phone number with at least 7 digits")
    return value


GroupName = Annotated[str, AfterValidator(group_name)]
Label = Annotated[str, AfterValidator(labelled)]
Worded = Annotated[str, AfterValidator(worded)]


class SafeInput(BaseModel):
    """Base for request bodies. Errors are reported against the field that caused them."""

    @field_validator("*", mode="after", check_fields=False)
    @classmethod
    def plausible(cls, value, info: ValidationInfo):
        if info.field_name == "password":
            return value
        if isinstance(value, str):
            no_control_characters(value)
        elif isinstance(value, date) and not FIRST_YEAR <= value.year <= LAST_YEAR:
            raise ValueError(f"Use a year between {FIRST_YEAR} and {LAST_YEAR}")
        return value
