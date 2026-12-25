"""The fixed shape that Claude must return for one prescription. Complete: do not change without a decision."""

from typing import Literal

from pydantic import BaseModel, Field

UnclearField = Literal["name", "strength", "frequency", "duration", "instructions"]


class ReadMedicine(BaseModel):
    source_page: int = Field(description="Page number, starting at 1.")
    line: int = Field(description="Position among the medicines on that page, starting at 1.")
    line_text: str = Field(description="The full line exactly as written, with [?] for unreadable parts.")
    name: str | None = Field(description="Medicine name exactly as written, without strength or form.")
    strength: str | None = Field(description="Strength exactly as written, with its unit, such as '500 mg'.")
    form: str | None = Field(description="Tablet, capsule, syrup, drops and so on, only if written.")
    frequency: str | None = Field(description="Frequency exactly as written, such as '1-0-1' or 'BD'.")
    times_per_day: int | None = Field(
        description="Your own reading of how many times on each day. Null if not daily, not written or unclear."
    )
    duration: str | None = Field(description="Duration exactly as written, such as '5 days'.")
    instructions: str | None = Field(description="Other instructions exactly as written, such as 'after food'.")
    action: Literal["take", "stop", "unclear"] = Field(
        description="'stop' if the line is crossed out or says to stop. 'unclear' if you cannot tell."
    )
    unclear_fields: list[UnclearField] = Field(
        description="Fields that are written but that you cannot read with certainty. Their value must be null."
    )


class ReadPrescription(BaseModel):
    date_text: str | None = Field(description="Prescription date exactly as written. Null if none or unclear.")
    date_unclear: bool = Field(description="True if a date is written but you cannot read it with certainty.")
    doctor_name: str | None
    medicines: list[ReadMedicine]
