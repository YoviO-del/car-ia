from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from models import Profile, ReviewUsage
from privacy import account_key


def reserve_review(db, limit):
    """One atomic reservation per paid attempt, shared by all instances."""
    today = datetime.now(timezone.utc).date()
    with db.begin():
        dialect = db.get_bind().dialect.name
        if dialect == "mysql":
            stmt = insert(ReviewUsage).values(day=today, attempts=0)
            db.execute(stmt.on_duplicate_key_update(day=ReviewUsage.day))
        else:
            builder = pg_insert if dialect == "postgresql" else sqlite_insert
            db.execute(builder(ReviewUsage).values(day=today, attempts=0).on_conflict_do_nothing())
        result = db.execute(update(ReviewUsage).where(
            ReviewUsage.day == today, ReviewUsage.attempts < limit
        ).values(attempts=ReviewUsage.attempts + 1))
        if result.rowcount != 1:
            raise HTTPException(429, "The daily review limit has been reached. Try again after midnight UTC.")


def profile_row(db, uid, create=False, lock=False):
    uid = account_key(uid)
    if create and db.get_bind().dialect.name == "mysql":
        stmt = insert(Profile).values(id=uid, report_JSON={"reports": []})
        db.execute(stmt.on_duplicate_key_update(id=Profile.id))
    if create and db.get_bind().dialect.name == "postgresql":
        db.execute(pg_insert(Profile).values(
            id=uid, report_JSON={"reports": []}).on_conflict_do_nothing())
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


def read_dashboard(db, uid):
    with db.begin():
        row = profile_row(db, uid)
        data = row.report_JSON if row else {}
        return {"reports": data.get("reports", []), "my_profile_url": data.get("my_profile_url")}


def read_reports(db, uid):
    return read_dashboard(db, uid)["reports"]


def forget_link(db, uid):
    with db.begin():
        row = profile_row(db, uid, lock=True)
        if row:
            row.report_JSON = {k: v for k, v in row.report_JSON.items() if k != "my_profile_url"}


def check_replacement(items, expected):
    """Recheck the user's confirmation under the row lock in case another tab saved first."""
    if expected is not None and expected != (items[0]["id"] if len(items) >= 3 else "none"):
        raise HTTPException(409, "Saved reports changed. Review your list and try again.")


def save_report(db, uid, url, report, rid=None, previous=None, expected_replacement=None,
                *, save_as_mine=False):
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
        data = {**row.report_JSON, "reports": items[-3:]}
        # Only a successful, explicitly personal submission sets the shortcut.
        if save_as_mine:
            data["my_profile_url"] = url
        row.report_JSON = data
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
