import argparse
import csv
import os
import re
from pathlib import Path

import nh3
from sqlalchemy import Float, String, create_engine, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

ROOT = Path(__file__).resolve().parent
SCORES = ("inclusion_score", "growth_score", "economy_score", "community_score")
engine = create_engine(os.getenv("IGS_DB_URL", f"sqlite:///{ROOT / 'igs_data.db'}"))
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


class CensusTract(Base):
    __tablename__ = "census_tracts"

    id: Mapped[int] = mapped_column(primary_key=True)
    census_tract: Mapped[str] = mapped_column(String(11), unique=True)
    inclusion_score: Mapped[float] = mapped_column(Float)
    growth_score: Mapped[float] = mapped_column(Float)
    economy_score: Mapped[float] = mapped_column(Float)
    community_score: Mapped[float] = mapped_column(Float)


def init_db(*csv_paths):
    Base.metadata.create_all(engine)
    inserted = 0
    with SessionLocal.begin() as session:
        seen = set(session.scalars(select(CensusTract.census_tract)))
        for path in csv_paths or (ROOT / "igs_data.csv",):
            with open(path, newline="", encoding="utf-8-sig") as source:
                reader = csv.DictReader(source)
                if not {"census_tract", *SCORES}.issubset(reader.fieldnames or []):
                    raise ValueError(f"{path}: missing required CSV columns")
                for line, row in enumerate(reader, start=2):
                    tract = nh3.clean((row["census_tract"] or "").strip(), tags=set())
                    if not re.fullmatch(r"[0-9]{11}", tract):
                        raise ValueError(f"{path}:{line}: expected an 11-digit tract ID")
                    if tract in seen:
                        continue
                    try:
                        scores = {name: float(row[name]) for name in SCORES}
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"{path}:{line}: expected numeric scores") from exc
                    if not all(0 <= value <= 100 for value in scores.values()):
                        raise ValueError(f"{path}:{line}: scores must be between 0 and 100")
                    query = insert(CensusTract).values(census_tract=tract, **scores)
                    result = session.execute(query.on_conflict_do_nothing(index_elements=["census_tract"]))
                    inserted += result.rowcount
                    seen.add(tract)
    return inserted


def get_db():
    with SessionLocal() as session:
        yield session


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import census tract CSV files.")
    parser.add_argument("csv", nargs="*", type=Path)
    args = parser.parse_args()
    print(f"Inserted {init_db(*args.csv)} tract(s).")
