"""People and their contacts. Spec: specs/family.md"""

import re
from datetime import date

from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from starlette.exceptions import HTTPException

from medbot import db
from medbot.dates import age_on, typed_date
from medbot.forms import needed, optional

SEXES = ("female", "male", "other")


def _birth_date(text: str) -> str | None:
    if not text.strip():
        return None
    born = typed_date(text)
    if born is None:
        raise HTTPException(400, "Type the date of birth with the month in letters, such as 05 MAR 1960.")
    if born > date.today():
        raise HTTPException(400, "The date of birth is in the future. Check it.")
    return born.isoformat()


def _details(
    name: str = Form(""), date_of_birth: str = Form(""), sex: str = Form(""),
    blood_group: str = Form(""), blood_group_source: str = Form(""),
) -> dict:
    values = {
        "name": needed(name, "The name is needed."),
        "date_of_birth": _birth_date(date_of_birth),
        "sex": optional(sex),
        "blood_group": optional(blood_group),
        "blood_group_source": optional(blood_group_source),
    }
    if values["sex"] not in (None, *SEXES):
        raise HTTPException(400, "Choose female, male or other, or leave it empty.")
    if (values["blood_group"] is None) != (values["blood_group_source"] is None):
        raise HTTPException(400, "Give the blood group and the report it was copied from, or neither.")
    return values


def _phone(text: str) -> str:
    text = text.strip()
    if not re.fullmatch(r"[+]?[0-9 -]+", text) or not 7 <= len(re.findall("[0-9]", text)) <= 15:
        raise HTTPException(400, "The phone number needs 7 to 15 digits. Spaces, hyphens and a + at the start are fine.")
    return text


def _order(text: str, what: str) -> int:
    if not re.fullmatch(r"[0-9]{1,3}", text.strip()) or int(text) == 0:
        raise HTTPException(400, f"The {what} must be a whole number from 1.")
    return int(text)


def _contact(
    name: str = Form(""), relation: str = Form(""), phone: str = Form(""),
    call_order: str = Form(""), decision_order: str = Form(""),
) -> dict:
    return {
        "name": needed(name, "The name of the contact is needed."),
        "relation": needed(relation, "The relation is needed, such as son or family doctor."),
        "phone": _phone(phone),
        "call_order": _order(call_order, "calling order"),
        "decision_order": _order(decision_order, "decision order") if decision_order.strip() else None,
    }


def add_routes(app: FastAPI, page, connection) -> None:
    def found(conn, person_id: int):
        person = db.person(conn, person_id)
        if person is None:
            raise HTTPException(404, "There is no such person.")
        return person

    def save(conn, person_id: int | None, values: dict):
        try:
            person_id = db.save_person(conn, person_id, values)
        except db.NameTaken:
            raise HTTPException(400, "Another person already has this name.") from None
        return back_to(person_id)

    def back_to(person_id: int):
        return RedirectResponse(f"/people/{person_id}", status_code=303)

    @app.post("/people")
    def add_person(values=Depends(_details), conn=Depends(connection)):
        return save(conn, None, values)

    @app.get("/people/{person_id:int}")
    def show_person(request: Request, person_id: int, conn=Depends(connection)):
        person = found(conn, person_id)
        return page(
            request, "person.html", person=person, age=age_on(person["date_of_birth"], date.today()),
            contacts=db.contacts(conn, person_id),
            documents=[d for d in db.documents(conn) if d["person_id"] == person_id],
        )

    @app.post("/people/{person_id:int}")
    def change_person(person_id: int, values=Depends(_details), conn=Depends(connection)):
        found(conn, person_id)
        return save(conn, person_id, values)

    @app.post("/people/{person_id:int}/contacts")
    def add_contact(person_id: int, values=Depends(_contact), conn=Depends(connection)):
        found(conn, person_id)
        db.add_contact(conn, person_id, values)
        return back_to(person_id)

    @app.post("/contacts/{contact_id:int}/remove")
    def remove_contact(contact_id: int, conn=Depends(connection)):
        person_id = db.remove_contact(conn, contact_id)
        if person_id is None:
            raise HTTPException(404, "There is no such contact.")
        return back_to(person_id)
