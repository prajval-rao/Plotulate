from src.routers.schema import QuerySpec
import operator
from datetime import date, datetime
from sqlalchemy import MetaData, Table, select, func, Date, DateTime, Boolean
from sqlalchemy.orm import Session

AGG = {"sum": func.sum, "avg": func.avg, "count": func.count,
       "min": func.min, "max": func.max}

OPS = {
    "=": operator.eq, "!=": operator.ne,
    ">": operator.gt, "<": operator.lt,
    ">=": operator.ge, "<=": operator.le,
    "in": lambda c, v: c.in_(v),
    "like": lambda c, v: c.like(f"%{v}%"),
}

MAX_ROWS = 1000

def coerce(c, value):
    if isinstance(value, list):                
        return [coerce(c, x) for x in value]
    if isinstance(value, str):
        if isinstance(c.type, DateTime):
            return datetime.fromisoformat(value)
        if isinstance(c.type, Date):
            return date.fromisoformat(value)
        if isinstance(c.type, Boolean):
            if value.lower() in ("true", "1"):
                return True
            elif value.lower() in ("false", "0"):
                return False
            raise ValueError(f"Invalid boolean value: {value!r}")
        try:
            return c.type.python_type(value)
        except (NotImplementedError, ValueError, TypeError):
            return value
    return value

def run_spec(spec: QuerySpec, table_name: str, db: Session) -> list[dict]:
    t = Table(table_name, MetaData(), autoload_with=db.get_bind())

    def col(name: str):
        if name not in t.c:
            raise ValueError(f"Unknown column: {name}")
        return t.c[name]

    dims = [col(d) for d in spec.dimensions]
    mets = []
    for m in spec.metrics:
        if m.agg not in AGG:
            raise ValueError(f"Unsupported aggregate: {m.agg}")
        mets.append(AGG[m.agg](col(m.column)).label(m.alias or f"{m.agg}_{m.column}"))

    q = select(*dims, *mets).select_from(t)

    for f in spec.filters:
        c = col(f.column)
        v = coerce(c, f.value)
        if f.op not in OPS:
            raise ValueError(f"Unsupported op: {f.op}")
        if f.op == "in" and not isinstance(v, list):
            raise ValueError("'in' requires a list value")
        q = q.where(OPS[f.op](c, v))

    if dims and mets:
        q = q.group_by(*dims)

    if spec.order_by:
        key = next((m for m in mets if m.name == spec.order_by), None)
        key = key if key is not None else col(spec.order_by)
        q = q.order_by(key.desc() if spec.descending else key.asc())

    q.limit(max(1, min(MAX_ROWS, spec.limit)))

    return [dict(r._mapping) for r in db.execute(q)]
    
