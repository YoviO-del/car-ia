from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert

from models import Profile


def profile_row(db, uid, create=False, lock=False):
    if create and db.get_bind().dialect.name == "mysql":
        stmt = insert(Profile).values(id=uid, report_JSON={"reports": []})
        db.execute(stmt.on_duplicate_key_update(id=Profile.id))
    query = select(Profile).where(Profile.id == uid)
    if lock or create:
        query = query.with_for_update()
    row = db.scalar(query)
    # Some MySQL tables compare text keys case-insensitively.
    if row is not None and row.id != uid:
        raise HTTPException(409, "Account identifier conflict")
    if create and row is None:
        row = Profile(id=uid, report_JSON={"reports": []})
        db.add(row)
    return row


def find(items, rid):
    for item in items:
        if item["id"] == rid:
            return item
    raise HTTPException(404, "Report not found")


def read_reports(db, uid):
    with db.begin():
        row = profile_row(db, uid)
        return row.report_JSON["reports"] if row else []


def check_replacement(items, expected):
    """Recheck the user's confirmation under the row lock in case another tab saved first."""
    if expected is not None and expected != (items[0]["id"] if len(items) >= 3 else "none"):
        raise HTTPException(409, "Saved reports changed. Review your list and try again.")


def save_report(db, uid, url, report, rid=None, previous=None, expected_replacement=None):
    with db.begin():
        row = profile_row(db, uid, create=rid is None, lock=True)
        items = list(row.report_JSON["reports"]) if row else []
        check_replacement(items, expected_replacement)
        if rid is not None:
            old = find(items, rid)
            if old != previous:
                raise HTTPException(409, "Report changed during analysis")
            items.remove(old)
        item = {"id": rid or str(uuid4()), "created_at": datetime.now(timezone.utc).isoformat(),
                "profile_url": url, "report": report}
        items.append(item)
        items.sort(key=lambda x: datetime.fromisoformat(x["created_at"]).timestamp())
        row.report_JSON = {**row.report_JSON, "reports": items[-3:]}
        return item


def delete_reports(db, uid, rid=None):
    with db.begin():
        row = profile_row(db, uid, lock=True)
        items = list(row.report_JSON["reports"]) if row else []
        if rid is not None:
            items.remove(find(items, rid))
        else:
            items.clear()
        if row:
            row.report_JSON = {**row.report_JSON, "reports": items}
