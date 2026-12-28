"""The review app. Spec: specs/review.md"""

import hashlib
import re
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path

import anthropic
from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from medbot import db, people
from medbot.config import Settings
from medbot.dates import show_date, typed_date
from medbot.extraction import ExtractionFailed, ExtractionResult, extract
from medbot.forms import chosen_person
from medbot.ingest import MAX_BYTES, UnsupportedFile, identify, prepare_for_reading
from medbot.parsing import parse_indian_date, same_value
from medbot.prompt import PROMPT_VERSION

Extractor = Callable[[bytes, str], ExtractionResult]

FIELDS = ("name", "strength", "frequency", "duration", "instructions", "action")
ACTIONS = ("take", "stop", "unclear")
MAX_COUNT = 999


def _claude(settings: Settings) -> Extractor:
    def read(data: bytes, media_type: str) -> ExtractionResult:
        try:
            return extract(data, media_type, anthropic.Anthropic(), settings.model, settings.effort)
        except TypeError as error:
            # The SDK raises TypeError when it finds no key
            if "authentication" not in str(error):
                raise
            raise ExtractionFailed("no_api_key") from None

    return read


def _reading_value(medicine, field: str) -> str | None:
    return "unclear" if field in medicine["unclear_fields"] else medicine[field]


def _state(medicine, review) -> str:
    if review is not None:
        return "done" if review["decision"] else "disagreed"
    return "needs_typing" if medicine["flagged"] else "ready"


def _values(name: str, strength: str, frequency: str, duration: str, instructions: str, action: str) -> dict:
    """What a person typed. Blank means not written; "unclear" means written but unreadable."""
    values = {"name": name, "strength": strength, "frequency": frequency, "duration": duration,
              "instructions": instructions}
    for field, text in values.items():
        text = text.strip()
        values[field] = "unclear" if text.lower() == "unclear" else text or None
    if values["name"] is None:
        raise HTTPException(400, "The name is needed. Type unclear if you cannot read it.")
    if action not in ACTIONS:
        raise HTTPException(400, "Choose take, stop or unclear.")
    return values | {"action": action}


def _typed_form(
    name: str = Form(""), strength: str = Form(""), frequency: str = Form(""),
    duration: str = Form(""), instructions: str = Form(""), action: str = Form("take"),
) -> tuple[str, str, str, str, str, str]:
    return name, strength, frequency, duration, instructions, action


def _count(text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,3}", text.strip()) or int(text) > MAX_COUNT:
        raise HTTPException(400, "The number of medicines must be a whole number, 0 or more.")
    return int(text)


def _document_date(text: str) -> str:
    """Stored as year-month-day."""
    if text.strip().lower() == "unknown":
        return "unknown"
    if typed := typed_date(text):
        return typed.isoformat()
    raise HTTPException(400, "Type the date with the month in letters, such as 05 MAR 2026, or type unknown.")


def create_app(settings: Settings, extractor: Extractor | None = None) -> FastAPI:
    read = extractor or _claude(settings)
    db.connect(settings.data_dir, settings.person_name).close()
    templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
    templates.env.globals["show_date"] = show_date
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def own_pages_only(request: Request, call_next):
        # A browser always names the sending site on a cross-site POST
        origin = request.headers.get("origin")
        own = f"{request.url.scheme}://{request.headers.get('host')}"
        if request.method not in ("GET", "HEAD") and origin not in (None, own):
            return PlainTextResponse("This request did not come from the app, so it was refused.", 403)
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        return response

    def connection() -> Iterator:
        conn = db.connect(settings.data_dir, settings.person_name)
        try:
            yield conn
        finally:
            conn.close()

    def page(request: Request, template: str, status: int = 200, **context):
        return templates.TemplateResponse(request, template, context, status_code=status)

    @app.exception_handler(RequestValidationError)
    def explain_unusable(request: Request, error: RequestValidationError):
        places = [problem["loc"] for problem in error.errors()]
        if any(place[0] == "path" for place in places):
            return explain(request, HTTPException(404, "There is no such page."))
        if ("body", "file") in places:
            return explain(request, HTTPException(400, "Choose a photo or PDF first."))
        return explain(request, HTTPException(400, "The form could not be used. Go back and fill it in again."))

    @app.exception_handler(OverflowError)
    def explain_huge_id(request: Request, error: OverflowError):
        # An id too large for SQLite. No other number from a request can be this large.
        return explain(request, HTTPException(404, "There is no such page."))

    @app.exception_handler(HTTPException)
    def explain(request: Request, error: HTTPException):
        back = re.match(r"/documents/([0-9]+)", request.url.path)
        link = f"/documents/{back.group(1)}/review" if back and error.status_code != 404 else "/"
        if request.url.path.startswith("/entries/"):
            link = request.headers.get("referer") or "/"
        person = re.match(r"/people/[0-9]+", request.url.path)
        if person and error.status_code != 404:
            link = person.group()
        return page(request, "error.html", error.status_code, message=error.detail, back=link)

    def found(conn, document_id: int):
        document = db.document(conn, document_id)
        if document is None:
            raise HTTPException(404, "There is no such document.")
        return document

    def open_document(conn, document_id: int):
        document = found(conn, document_id)
        if document["finished_at"]:
            raise HTTPException(409, "This document is finished and cannot be changed.")
        return document

    def counted_document(conn, document_id: int):
        document = open_document(conn, document_id)
        if document["medicine_count"] is None:
            raise HTTPException(409, "Count the medicines and give the date first.")
        return document

    def back_to(document_id: int):
        return RedirectResponse(f"/documents/{document_id}/review", status_code=303)

    def original(document) -> Path:
        return settings.data_dir / document["storage_key"]

    def run_reading(conn, document) -> None:
        try:
            copy, media_type = prepare_for_reading(original(document).read_bytes(), document["media_type"])
            result = read(copy, media_type)
        except ExtractionFailed as error:
            db.add_failed_extraction(conn, document["id"], settings.model, PROMPT_VERSION, error.code)
            return
        db.add_extraction(conn, document["id"], PROMPT_VERSION, result, date.today())

    @app.get("/")
    def index(request: Request, conn=Depends(connection)):
        return page(request, "index.html", documents=db.documents(conn), people=db.people(conn),
                    last_backup=db.last_backup(conn))

    def already_filed(conn, sha256: str, person: int):
        existing = db.find_document(conn, sha256)
        if existing is None:
            return None
        if existing["person_id"] != person:
            raise HTTPException(409, f"This file is already filed for {existing['person_name']}. It was not stored again.")
        return back_to(existing["id"])

    @app.post("/documents")
    def upload(file: UploadFile = File(...), person_id: str = Form(""), conn=Depends(connection)):
        person = chosen_person(person_id, db.people(conn))
        data = file.file.read(MAX_BYTES + 1)
        try:
            media_type = identify(data)
            prepare_for_reading(data, media_type)
        except UnsupportedFile as error:
            raise HTTPException(400, str(error)) from None
        sha256 = hashlib.sha256(data).hexdigest()
        if answer := already_filed(conn, sha256, person):
            return answer
        key = f"files/{sha256}"
        path = settings.data_dir / key
        path.parent.mkdir(exist_ok=True, mode=0o700)
        path.write_bytes(data)
        document_id = db.add_document(conn, person, file.filename or "unnamed", sha256, media_type, key)
        if document_id is None:
            return already_filed(conn, sha256, person)
        run_reading(conn, db.document(conn, document_id))
        return back_to(document_id)

    @app.post("/documents/{document_id}/person")
    def move(document_id: int, person_id: str = Form(""), conn=Depends(connection)):
        open_document(conn, document_id)
        db.move_document(conn, document_id, chosen_person(person_id, db.people(conn)))
        return back_to(document_id)

    @app.get("/documents/{document_id}/file")
    def show_file(document_id: int, conn=Depends(connection)):
        document = found(conn, document_id)
        return FileResponse(
            original(document), media_type=document["media_type"], headers={"X-Content-Type-Options": "nosniff"}
        )

    def entry(conn, medicine) -> dict:
        """Only what the person may see in this state is handed to the page."""
        review = db.review(conn, medicine["id"])
        state = _state(medicine, review)
        shown = {"id": medicine["id"], "state": state, "page": medicine["source_page"], "line": medicine["line"]}
        if state == "needs_typing":
            shown["messages"] = db.medicine_flags(conn, medicine["id"])
        elif state == "done":
            shown["decision"] = review["decision"]
            shown["values"] = {f: review[f] for f in FIELDS}
        else:
            shown["read"] = {f: _reading_value(medicine, f) for f in FIELDS}
            shown["line_text"] = medicine["line_text"]
            if state == "disagreed":
                shown["typed"] = {f: review[f"typed_{f}"] for f in FIELDS}
        return shown

    @app.get("/documents/{document_id}/review")
    def review_page(request: Request, document_id: int, conn=Depends(connection)):
        document = found(conn, document_id)
        extraction = db.successful_extraction(conn, document_id)
        context = {"document": document, "failed": extraction is None, "fields": FIELDS,
                   "others": [p for p in db.people(conn) if p["id"] != document["person_id"]]}
        if extraction is not None and document["medicine_count"] is not None:
            entries = [entry(conn, m) for m in db.medicines(conn, extraction["id"])]
            reading = db.json_reading(extraction)
            written = reading["date_text"]
            parsed = parse_indian_date(written) if written else None
            typed = document["document_date"]
            context |= {
                "entries": entries,
                "added": db.added_reviews(conn, document_id),
                "warnings": db.document_flags(conn, extraction["id"]),
                "read_date": (show_date(parsed.isoformat()) if parsed else written)
                if written and (parsed is None or parsed.isoformat() != typed) else None,
                "kept": db.kept_count(conn, document_id),
            }
        return page(request, "review.html", **context)

    @app.post("/documents/{document_id}/basics")
    def basics(
        document_id: int, medicine_count: str = Form(""), date: str = Form(""), conn=Depends(connection)
    ):
        document = open_document(conn, document_id)
        count, written = _count(medicine_count), _document_date(date)
        if db.successful_extraction(conn, document_id) is None:
            raise HTTPException(409, "This document has not been read yet.")
        if document["medicine_count"] not in (None, count):
            raise HTTPException(409, "The count is locked. Use the I miscounted step to change it.")
        db.set_basics(conn, document_id, count, written)
        return back_to(document_id)

    @app.post("/documents/{document_id}/recount")
    def recount(document_id: int, medicine_count: str = Form(""), conn=Depends(connection)):
        counted_document(conn, document_id)
        db.recount(conn, document_id, _count(medicine_count))
        return back_to(document_id)

    @app.post("/documents/{document_id}/extract")
    def read_again(document_id: int, conn=Depends(connection)):
        document = open_document(conn, document_id)
        if db.successful_extraction(conn, document_id) is not None:
            raise HTTPException(409, "This document has already been read.")
        run_reading(conn, document)
        return back_to(document_id)

    @app.post("/documents/{document_id}/entries")
    def add_entry(document_id: int, form=Depends(_typed_form), conn=Depends(connection)):
        counted_document(conn, document_id)
        db.decide(conn, document_id, None, "added", _values(*form))
        return back_to(document_id)

    @app.post("/documents/{document_id}/finish")
    def finish(document_id: int, conn=Depends(connection)):
        document = counted_document(conn, document_id)
        extraction = db.successful_extraction(conn, document_id)
        waiting = [
            m for m in db.medicines(conn, extraction["id"])
            if _state(m, db.review(conn, m["id"])) != "done"
        ]
        if waiting:
            raise HTTPException(409, f"{len(waiting)} entries still need your decision.")
        kept, counted = db.kept_count(conn, document_id), document["medicine_count"]
        if kept != counted:
            raise HTTPException(409, f"You counted {counted} medicines and there are {kept} entries. Check the page.")
        db.finish(conn, document_id)
        return RedirectResponse(f"/medicines?person={document['person_id']}", status_code=303)

    def entry_for(conn, medicine_id: int, allowed: tuple[str, ...]):
        medicine = db.medicine(conn, medicine_id)
        if medicine is None:
            raise HTTPException(404, "There is no such entry.")
        counted_document(conn, medicine["document_id"])
        if _state(medicine, db.review(conn, medicine_id)) not in allowed:
            raise HTTPException(409, "That step is not possible for this entry now.")
        return medicine

    @app.post("/entries/{medicine_id}/type")
    def type_entry(medicine_id: int, form=Depends(_typed_form), conn=Depends(connection)):
        medicine = entry_for(conn, medicine_id, ("needs_typing",))
        typed = _values(*form)
        reading = {f: _reading_value(medicine, f) for f in FIELDS}
        db.save_typed(conn, medicine["document_id"], medicine_id, typed)
        if all(same_value(f, typed[f], reading[f]) for f in FIELDS):
            db.decide(conn, medicine["document_id"], medicine_id, "confirmed", reading)
        return back_to(medicine["document_id"])

    @app.post("/entries/{medicine_id}/save")
    def save_entry(medicine_id: int, form=Depends(_typed_form), conn=Depends(connection)):
        medicine = entry_for(conn, medicine_id, ("ready", "disagreed"))
        values = _values(*form)
        same = all(same_value(f, values[f], _reading_value(medicine, f)) for f in FIELDS)
        db.decide(conn, medicine["document_id"], medicine_id, "confirmed" if same else "corrected", values)
        return back_to(medicine["document_id"])

    @app.post("/entries/{medicine_id}/accept")
    def accept_entry(medicine_id: int, conn=Depends(connection)):
        medicine = entry_for(conn, medicine_id, ("ready",))
        reading = {f: _reading_value(medicine, f) for f in FIELDS}
        db.decide(conn, medicine["document_id"], medicine_id, "confirmed", reading)
        return back_to(medicine["document_id"])

    @app.post("/entries/{medicine_id}/reject")
    def reject_entry(medicine_id: int, conn=Depends(connection)):
        medicine = entry_for(conn, medicine_id, ("needs_typing", "ready", "disagreed"))
        db.decide(conn, medicine["document_id"], medicine_id, "rejected")
        return back_to(medicine["document_id"])

    @app.get("/medicines")
    def medicines(request: Request, person: str | None = None, conn=Depends(connection)):
        shown = [p for p in db.people(conn) if person in (None, str(p["id"]))]
        if not shown:
            raise HTTPException(404, "There is no such person.")
        rows = db.confirmed_medicines(conn)
        groups = [(p, [row for row in rows if row["person_id"] == p["id"]]) for p in shown]
        return page(request, "medicines.html", groups=groups)

    people.add_routes(app, page, connection)
    return app
