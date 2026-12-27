"""The fixed shape that Claude must return for one paper that is not a prescription. Complete: do not change without a decision."""

from typing import Literal

from pydantic import BaseModel, Field

UnclearPaperField = Literal["name", "date_text", "reaction", "device", "strength", "frequency"]


class ReadFact(BaseModel):
    kind: Literal["allergy", "no_known_allergies", "condition", "operation", "medicine"]
    source_page: int = Field(description="Page number, starting at 1.")
    line_text: str = Field(description="The full line or sentence exactly as written, with [?] for unreadable parts.")
    name: str | None = Field(
        description="The substance, condition, operation or medicine exactly as written. Null for no_known_allergies."
    )
    date_text: str | None = Field(description="Date or year of this fact exactly as written, only if the line gives one.")
    side: Literal["left", "right", "both"] | None = Field(description="Only if written.")
    reaction: str | None = Field(description="Allergy only: the reaction exactly as written.")
    device: str | None = Field(description="Operation only: something left in the body, exactly as written.")
    strength: str | None = Field(description="Medicine only: exactly as written, with its unit.")
    frequency: str | None = Field(description="Medicine only: exactly as written, such as '1-0-1'.")
    unclear_fields: list[UnclearPaperField] = Field(
        description="Fields that are written but that you cannot read with certainty. Their value must be null."
    )


class ReadPaper(BaseModel):
    patient_name: str | None = Field(description="The patient's name exactly as written. Null if none or unclear.")
    date_text: str | None = Field(description="The date of the paper exactly as written. Null if none or unclear.")
    facts: list[ReadFact]
