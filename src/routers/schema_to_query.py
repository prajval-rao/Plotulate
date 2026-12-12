from sqlalchemy import MetaData, Table
from sqlalchemy.orm import Session
from src.routers.schema import QuerySpec

from datetime import date, datetime
from sqlalchemy import MetaData, Table, select, func, Date, DateTime
from sqlalchemy.orm import Session

AGG = {"sum": func.sum, "avg": func.avg, "count": func.count,
       "min": func.min, "max": func.max}

def run_spec(spec: QuerySpec, table_name: str, db: Session) -> list[dict]:
    t = Table(table_name, MetaData(), autoload_with=db.get_bind())

    def col(name: str):
        if name not in t.c:
            raise ValueError(f"Unknown column: {name}")
        return t.c[name]

    dims = [col(d) for d in spec.dimensions]
    mets = [AGG[m.agg](col(m.column)).label(m.alias or f"{m.agg}_{m.column}")
            for m in spec.metrics]

    q = select(*dims, *mets).select_from(t)

    for f in spec.filters:
        c = col(f.column)
        v = coerce(c, f.value)
        q = q.where({
            "=": c == v, "!=": c != v, ">": c > v, "<": c < v,
            ">=": c >= v, "<=": c <= v,
            "in": c.in_(v),
            "like": c.like(f"%{v}%"),
        }[f.op])

    if dims and mets:
        q = q.group_by(*dims)

    if spec.order_by:
        key = next((m for m in mets if m.name == spec.order_by), None)
        key = key if key is not None else col(spec.order_by)
        q = q.order_by(key.desc() if spec.descending else key.asc())

    q = q.limit(spec.limit)
    return [dict(r._mapping) for r in db.execute(q)]
    
