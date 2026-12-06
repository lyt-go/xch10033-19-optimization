"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS

# 风险立项办理的内部聚合集合：随种子建表并持久化，由 /api/risk-initiation 专用
# 接口读写；不作为第 19、20 个业务模块进入运营概览与健康检查的既有口径。
INTERNAL_COLLECTIONS = frozenset({"risk_credential", "initiation_case"})


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.active = ContextVar("workbench_transaction", default=None)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def edit(self, module):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            records = self.read(db, module)
            token = self.active.set((db, module, records))
            try:
                yield
                db.execute(
                    "UPDATE modules SET records=? WHERE name=?",
                    (json.dumps(records, ensure_ascii=False), module),
                )
            finally:
                self.active.reset(token)

    @contextmanager
    def multi_edit(self, *modules):
        """一个写事务内同时持有多个模块的记录列表，用于凭据核销等跨模块办理。

        所有检查与追加都在同一把 SQLite 写锁内完成，两个标签页并发提交同一
        凭据时，第二个事务只能在第一个提交后读到最新状态，从而保证凭据只核销一次。
        """
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            records_by_module = {module: self.read(db, module) for module in modules}
            token = self.active.set((db, "__multi__", records_by_module))
            try:
                yield records_by_module
                for module, records in records_by_module.items():
                    db.execute(
                        "UPDATE modules SET records=? WHERE name=?",
                        (json.dumps(records, ensure_ascii=False), module),
                    )
            finally:
                self.active.reset(token)

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        return sorted(name for name in SEED_ROWS if name not in INTERNAL_COLLECTIONS)

    def rows(self, module):
        active = self.active.get()
        if active:
            db, current, records = active
            if current == "__multi__":
                # 事务内显式持有的模块返回可变列表；其余模块走同一连接读快照，
                # 便于办理过程中读取关联模块（如凭据办理时读取评级记录）。
                return records[module] if module in records else self.read(db, module)
            return records if module == current else self.read(db, module)
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                if key in INTERNAL_COLLECTIONS:
                    continue
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
