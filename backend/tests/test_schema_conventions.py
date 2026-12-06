"""Checks the SQLAlchemy models against the Database Design §1 conventions, without a DB."""

import pytest
from sqlalchemy import Column, Float, ForeignKeyConstraint, PrimaryKeyConstraint, Table
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateTable

import app.models  # noqa: F401  (registers every table)
from app.core.database import Base

TABLES = list(Base.metadata.sorted_tables)
MARIADB_MAX_IDENTIFIER = 64


def _column_ddl(column: Column[object]) -> str:
    return str(column.type.compile(dialect=mysql.dialect()))


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_table_uses_innodb_utf8mb4(table: Table) -> None:
    assert table.kwargs.get("mysql_engine") == "InnoDB"
    assert table.kwargs.get("mysql_charset") == "utf8mb4"


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_constraint_and_index_names_fit_mariadb(table: Table) -> None:
    # MariaDB ignores primary-key names (always PRIMARY), so those stay unnamed.
    constraints = [c for c in table.constraints if not isinstance(c, PrimaryKeyConstraint)]
    names = [c.name for c in constraints] + [i.name for i in table.indexes]
    for name in names:
        assert isinstance(name, str), f"{table.name}: unnamed constraint or index"
        assert len(name) <= MARIADB_MAX_IDENTIFIER, name


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_foreign_keys_match_referenced_column_types(table: Table) -> None:
    """MariaDB refuses an FK whose column type (incl. UNSIGNED) differs from its target."""
    for fk in table.constraints:
        if not isinstance(fk, ForeignKeyConstraint):
            continue
        for element in fk.elements:
            assert _column_ddl(element.parent) == _column_ddl(element.column), (
                f"{table.name}.{element.parent.name} -> {element.target_fullname}"
            )


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_no_floating_point_columns(table: Table) -> None:
    for column in table.columns:
        assert not isinstance(column.type, Float), f"{table.name}.{column.name}"


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_money_columns_are_decimal_14_2(table: Table) -> None:
    money_names = ("amount", "total", "cash_counted")
    for column in table.columns:
        if column.name.endswith(money_names) or column.name.startswith("amount"):
            assert _column_ddl(column) == "DECIMAL(14, 2)", f"{table.name}.{column.name}"


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_ddl_compiles_for_mariadb(table: Table) -> None:
    CreateTable(table).compile(dialect=mysql.dialect(is_mariadb=True))
