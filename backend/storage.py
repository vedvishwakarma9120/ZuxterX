"""Private PostgreSQL storage for the Flask API."""
import json
import os
from datetime import datetime

import psycopg
from flask import g
from psycopg.types.json import Jsonb


def connection():
    if "database" not in g:
        g.database = psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=8)
    return g.database


def finish_request(response):
    db = g.get("database")
    if db is not None:
        if response.status_code < 400:
            db.commit()
        else:
            db.rollback()
    return response


def close_connection(_error):
    db = g.pop("database", None)
    if db is not None:
        db.close()


def json_data(value):
    return Jsonb(value, dumps=lambda obj: json.dumps(obj, default=datetime.isoformat))


class Table:
    def __init__(self, name):
        self.table = "zuxterx." + name

    def rows(self, where="true", params=(), *, order="", limit=None, lock=False):
        statement = f"select id, data from {self.table} where {where}"
        if order:
            statement += " order by " + order
        if limit is not None:
            statement += " limit %s"
            params = (*params, limit)
        if lock:
            statement += " for update"
        rows = []
        for uid, data in connection().execute(statement, params):
            data["_id"] = str(uid)
            for field in ("banExpires", "createdAt"):
                if data.get(field) and (field == "banExpires" or self.table != "zuxterx.profiles"):
                    data[field] = datetime.fromisoformat(data[field])
            rows.append(data)
        return rows

    def first(self, where, params):
        return next(iter(self.rows(where, params, limit=1)), None)

    def insert(self, data):
        return connection().execute(f"insert into {self.table}(data) values (%s) returning id", (json_data(data),)).fetchone()[0]

    def delete(self, where, params):
        return connection().execute(f"delete from {self.table} where {where}", params).rowcount

    def count(self, where, params):
        return connection().execute(f"select count(*) from {self.table} where {where}", params).fetchone()[0]

    def update(self, where, params, *, fields=None, increment=None, append=None, unique=None, remove=None):
        for row in self.rows(where, params, lock=True):
            uid = row.pop("_id")
            for key, value in (fields or {}).items():
                parent, dot, child = key.partition(".")
                if dot:
                    row.setdefault(parent, {})[child] = value
                else:
                    row[key] = value
            for key, value in (increment or {}).items():
                row[key] = row.get(key, 0) + value
            for key, value in (append or {}).items():
                row.setdefault(key, []).append(value)
            for key, value in (unique or {}).items():
                if value not in row.setdefault(key, []):
                    row[key].append(value)
            for key, value in (remove or {}).items():
                if isinstance(value, dict):
                    row[key] = [item for item in row.get(key, []) if not all(item.get(k) == v for k, v in value.items())]
                else:
                    row[key] = [item for item in row.get(key, []) if item != value]
            connection().execute(f"update {self.table} set data=%s where id=%s", (json_data(row), uid))
