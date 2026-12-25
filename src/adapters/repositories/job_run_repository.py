"""Günde bir kez koşması gereken işlerin kaydı (tablo: job_runs)."""

from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

_CLAIM = text("""
    INSERT INTO job_runs (name, last_run_on) VALUES (:name, :day)
    ON CONFLICT (name) DO UPDATE SET last_run_on = excluded.last_run_on
    WHERE job_runs.last_run_on < excluded.last_run_on
""")


def claim_daily_run(db: Session, name: str, day: date) -> bool:
    """`day` gününü `name` işi adına alır. Tek ifade olduğu için aynı günü yalnız bir süreç alabilir."""
    claimed = db.execute(_CLAIM, {"name": name, "day": day.isoformat()}).rowcount == 1
    db.commit()
    return claimed
