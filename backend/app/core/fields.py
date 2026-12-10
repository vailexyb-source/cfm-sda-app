"""Reusable pydantic field types for request bodies.

Optional text: the length limit sits on the `str` branch only (a limit on `str | None`
would be applied to None too), and `clean` trims it, turning blank input into None.
Required text: trimmed, and blank input is a validation error.
"""

from typing import Annotated

from pydantic import AfterValidator, Field

from app.core.text import clean, clean_required, normalize_phone

OptText30 = Annotated[Annotated[str, Field(max_length=30)] | None, AfterValidator(clean)]
OptText40 = Annotated[Annotated[str, Field(max_length=40)] | None, AfterValidator(clean)]
OptText60 = Annotated[Annotated[str, Field(max_length=60)] | None, AfterValidator(clean)]
OptText100 = Annotated[Annotated[str, Field(max_length=100)] | None, AfterValidator(clean)]
OptText150 = Annotated[Annotated[str, Field(max_length=150)] | None, AfterValidator(clean)]
OptText255 = Annotated[Annotated[str, Field(max_length=255)] | None, AfterValidator(clean)]
OptText500 = Annotated[Annotated[str, Field(max_length=500)] | None, AfterValidator(clean)]
OptText2000 = Annotated[Annotated[str, Field(max_length=2000)] | None, AfterValidator(clean)]

Text60 = Annotated[str, Field(min_length=1, max_length=60), AfterValidator(clean_required)]
Text100 = Annotated[str, Field(min_length=1, max_length=100), AfterValidator(clean_required)]
Text150 = Annotated[str, Field(min_length=1, max_length=150), AfterValidator(clean_required)]
Text500 = Annotated[str, Field(min_length=3, max_length=500), AfterValidator(clean_required)]

Phone = Annotated[Annotated[str, Field(max_length=30)] | None, AfterValidator(normalize_phone)]
