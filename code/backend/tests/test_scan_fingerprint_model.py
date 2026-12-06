import pytest
from sqlalchemy import (
    DateTime,
    Float,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    inspect,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Base, RegisteredSource, ScanFingerprint


def test_fresh_database_creates_scan_fingerprints_table():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        assert "scan_fingerprints" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_scan_fingerprints_schema():
    table = Base.metadata.tables["scan_fingerprints"]

    assert set(table.columns.keys()) == {
        "id",
        "source_id",
        "folder_key",
        "fingerprint",
        "entry_count",
        "mapped_count",
        "dir_mtime",
        "last_attempt_at",
        "updated_at",
    }

    # id is the PK
    assert [column.name for column in table.primary_key.columns] == ["id"]
    id_column = table.columns["id"]
    assert id_column.primary_key
    assert isinstance(id_column.type, Integer)

    # source_id: not null, FK CASCADE to registered_sources.id
    source_id = table.columns["source_id"]
    assert not source_id.nullable
    foreign_keys = list(source_id.foreign_keys)
    assert len(foreign_keys) == 1
    fk = foreign_keys[0]
    assert fk.target_fullname == "registered_sources.id"
    assert fk.ondelete == "CASCADE"

    # folder_key: not null
    folder_key = table.columns["folder_key"]
    assert not folder_key.nullable
    assert isinstance(folder_key.type, String)
    assert folder_key.type.length == 1000

    # fingerprint: String(64), nullable
    fingerprint = table.columns["fingerprint"]
    assert fingerprint.nullable
    assert isinstance(fingerprint.type, String)
    assert fingerprint.type.length == 64

    # nullable numeric / timestamp columns
    assert table.columns["entry_count"].nullable
    assert isinstance(table.columns["entry_count"].type, Integer)

    assert table.columns["mapped_count"].nullable
    assert isinstance(table.columns["mapped_count"].type, Integer)

    assert table.columns["dir_mtime"].nullable
    assert isinstance(table.columns["dir_mtime"].type, Float)

    assert table.columns["last_attempt_at"].nullable
    assert isinstance(table.columns["last_attempt_at"].type, DateTime)

    # updated_at: not null with default and onupdate
    updated_at = table.columns["updated_at"]
    assert not updated_at.nullable
    assert isinstance(updated_at.type, DateTime)
    assert updated_at.default is not None
    assert updated_at.onupdate is not None


def test_scan_fingerprints_unique_constraint_and_index():
    table = Base.metadata.tables["scan_fingerprints"]

    unique_constraints = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    assert len(unique_constraints) == 1
    constraint = unique_constraints[0]
    assert [column.name for column in constraint.columns] == [
        "source_id",
        "folder_key",
    ]
    assert constraint.name == "uq_scan_fingerprint"

    indexes = {index.name: index for index in table.indexes}
    assert "ix_scan_fingerprints_source" in indexes
    assert [column.name for column in indexes["ix_scan_fingerprints_source"].columns] == [
        "source_id"
    ]


def test_scan_fingerprints_unique_constraint_rejects_duplicate():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            source = RegisteredSource(
                name="Fingerprint Source",
                source_type="manual",
                base_path="/tmp/metadatarr-fingerprint-source",
            )
            session.add(source)
            session.commit()
            source_id = source.id

            session.add(
                ScanFingerprint(source_id=source_id, folder_key="Movies/Action")
            )
            session.commit()

            session.add(
                ScanFingerprint(source_id=source_id, folder_key="Movies/Action")
            )
            with pytest.raises(IntegrityError):
                session.commit()
    finally:
        engine.dispose()
