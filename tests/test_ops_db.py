"""ops_db.py のテスト。

規則の出どころ: 変更要件（.history/2026-12-13-変更要件-点検の手順ほか4件.md）の 4-12・4-13 と、
「依頼に無く自分で決めた項目」の 67（接続先の登録）、71（製品ごとの設定）、72（上限の既定値）、
73（ひな形の書き方）、74（文字の検査）、75（承認の記録）。
DB につなぐテストは、Python に付属の SQLite のファイルに対して行い、SQLAlchemy が無い環境では飛ばす。
SQLAlchemy のあるテストは `uv run --with sqlalchemy python3 -m unittest discover -s tests -t tests -q -k test_ops_db` で回す。
"""

import importlib.util
import json
import sqlite3
import sys
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from helpers import SCRIPTS, TempDirMixin, run_script, write

sys.path.insert(0, str(SCRIPTS))
import ops_db  # noqa: E402

HAS_SQLALCHEMY = importlib.util.find_spec("sqlalchemy") is not None
URL_ENV = "OPS_DB_URL_TEST"
READS = [{"table": "orders", "columns": ["id", "status"]}]


def deny(product: str) -> List[List[str]]:
    return ops_db.PROFILES[product]["deny"]


class TextInspection(unittest.TestCase):
    """74: 文字の検査（通す例と落とす例）"""

    def passes(self, sql: str, product: Optional[str] = None) -> None:
        self.assertEqual(ops_db.check_sql(sql, deny(product) if product else None), [], sql)

    def fails(self, sql: str, word: str, product: Optional[str] = None) -> None:
        reasons = ops_db.check_sql(sql, deny(product) if product else None)
        self.assertTrue(any(word in reason for reason in reasons), "%s → %s" % (sql, reasons))

    def test_passes_plain_select_and_with(self):
        self.passes("SELECT id, status FROM orders WHERE status = :status ORDER BY id")
        self.passes("select id from orders where id = :id;")
        self.passes("WITH recent AS (SELECT id FROM orders WHERE created_at > :since) SELECT count(*) FROM recent")
        self.passes("SELECT id, created_at::date FROM orders WHERE id = :id", "postgresql")

    def test_words_inside_quotes_do_not_fail(self):
        self.passes("SELECT id FROM orders WHERE note = 'INSERT INTO; DELETE -- /* x */ FOR UPDATE'")
        self.passes('SELECT "update" FROM orders WHERE memo = \'it\'\'s; done\'')
        self.passes("SELECT id FROM orders WHERE note = 'pg_sleep(10)'", "postgresql")

    def test_names_that_contain_words_do_not_fail(self):
        self.passes("SELECT updated_at, deleted, created_by, into_stock FROM orders WHERE id = :id")

    def test_fails_two_statements(self):
        self.fails("SELECT 1; SELECT 2", "2 つ以上の文")
        self.fails("SELECT 1; DROP TABLE orders", "2 つ以上の文")

    def test_fails_not_select_or_with(self):
        for sql in ("DELETE FROM orders", "UPDATE orders SET status = 'x'", "EXPLAIN ANALYZE SELECT 1",
                    "PRAGMA table_info(orders)", "(SELECT 1)", "SHOW TABLES", "SELECTED"):
            self.fails(sql, "SELECT か WITH で始まっていない")

    def test_fails_into(self):
        self.fails("SELECT id INTO backup FROM orders", "INTO")
        self.fails("SELECT id FROM orders INTO OUTFILE '/tmp/x'", "INTO")

    def test_fails_row_locks(self):
        for sql in ("SELECT id FROM orders FOR UPDATE", "SELECT id FROM orders for share",
                    "SELECT id FROM orders FOR NO KEY UPDATE", "SELECT id FROM orders FOR KEY SHARE"):
            self.fails(sql, "FOR UPDATE")

    def test_fails_write_inside_with(self):
        for word in ("INSERT INTO log VALUES (1)", "UPDATE orders SET status = 'x'", "DELETE FROM orders",
                     "MERGE INTO orders USING x ON true WHEN MATCHED THEN DO NOTHING"):
            self.fails("WITH moved AS (%s RETURNING id) SELECT * FROM moved" % word, "書き換えや実行の語")

    def test_fails_comments(self):
        self.fails("SELECT id FROM orders -- 全件", "コメント")
        self.fails("SELECT id /* 全件 */ FROM orders", "コメント")

    def test_fails_text_that_hides_the_end_of_a_string(self):
        self.fails("SELECT id FROM orders WHERE note = 'a\\' OR 1 = 1", "\\")
        self.fails("SELECT id FROM orders WHERE note = 'abc", "閉じていない")
        self.fails("SELECT $$a$$", "$ で囲む文字列")
        self.fails("SELECT [a'] FROM t WHERE x = 'b'", "[ ] の中に引用符")

    def test_fails_bind_name_inside_quotes(self):
        self.fails("SELECT id FROM orders WHERE status = ':status'", "引用符の中に :名前")
        self.passes("SELECT id FROM orders WHERE at > '2026-12-13 10:30:00'")

    def test_fails_product_specific_writing(self):
        self.fails("SELECT pg_sleep(100)", "pg_sleep", "postgresql")
        self.fails("SELECT pg_read_file('/etc/passwd')", "ファイルを読む", "postgresql")
        self.fails("SELECT nextval('orders_id_seq')", "連番", "postgresql")
        self.fails("SELECT SLEEP(100)", "SLEEP", "mysql")
        self.fails("SELECT id FROM orders LOCK IN SHARE MODE", "LOCK IN SHARE MODE", "mysql")
        self.fails("SELECT id FROM orders # 全件", "#", "mysql")
        self.fails("SELECT * FROM OPENROWSET('x', 'y', 'z')", "OPENROWSET", "mssql")
        self.fails("SELECT id FROM orders WITH (UPDLOCK)", "UPDLOCK", "mssql")
        self.fails("SELECT load_extension('x')", "拡張", "sqlite")
        # ほかの製品の書き方では落とさない
        self.passes("SELECT sleep_minutes FROM orders", "mysql")

    def test_template_params(self):
        self.assertEqual(ops_db.template_params("SELECT a::text FROM t WHERE a = :a AND b IN (:b, :a) AND c = 'x:y'"), ["a", "b"])


class Profiles(unittest.TestCase):
    """71: 製品ごとの設定"""

    def test_three_products_and_sqlite_have_the_same_items(self):
        for name in ("postgresql", "mysql", "mssql", "sqlite"):
            profile = ops_db.PROFILES[name]
            for key in ("explain", "rows", "limits", "read_only", "timeout_errors", "lock_errors", "deny", "status"):
                self.assertIn(key, profile, name)
            self.assertIn("{sql}", profile["explain"]["statement"])
        for name in ("postgresql", "mysql", "mssql"):
            self.assertEqual(set(ops_db.PROFILES[name]["status"]), {kind for kind, _title in ops_db.STATUS_KINDS})

    def test_explain_statements_do_not_execute_the_sql(self):
        for name in ("postgresql", "mysql", "mssql", "sqlite"):
            explain = ops_db.PROFILES[name]["explain"]
            self.assertNotIn("ANALYZE", " ".join([explain["statement"]] + explain["before"]).upper(), name)

    def test_status_sql_passes_the_text_inspection(self):
        # 状態を見る SQL は最初から承認済みとして扱うので、読むだけの文であることを確かめる（SHOW は MySQL の複製だけ）
        for name, profile in ops_db.PROFILES.items():
            for kind, statements in profile["status"].items():
                for statement in statements:
                    if statement.startswith("SHOW REPLICA STATUS"):
                        continue
                    self.assertEqual(ops_db.check_sql(statement), [], "%s %s" % (name, kind))

    def test_read_plan_json_takes_the_largest_number(self):
        # --profile で足す製品の読み方（json）: keys の値を全体から集める
        rule = {"format": "json", "keys": ["Plan Rows"]}
        plan = [[json.dumps([{"Plan": {"Plan Rows": 10, "Total Cost": 5.5, "Plans": [{"Plan Rows": 2500, "Total Cost": 1.0}]}}])]]
        self.assertEqual(max(ops_db.read_plan(plan, rule)), 2500)
        self.assertEqual(max(ops_db.read_plan(plan, ops_db.PROFILES["postgresql"]["cost"])), 5.5)
        parsed = [[[{"Plan": {"Plan Rows": 7}}]]]  # ドライバーが JSON を読んで返す場合
        self.assertEqual(ops_db.read_plan(parsed, rule), [7.0])

    # 下の実行計画は、100 万行の表 orders（索引は id と customer_id）に対して、実物の製品が返した形を縮めたもの

    def pg_rows(self, plan: dict, tables: Optional[Dict[str, float]] = None) -> float:
        sizes = {"orders": 1000000.0} if tables is None else tables
        return max(ops_db.plan_rows_postgresql([[[{"Plan": plan}]]], lambda schema, name: sizes.get(name)))

    def test_postgresql_full_scan_counts_the_table_not_the_returned_rows(self):
        # 索引の無い列で絞り込む: 返す行数（Plan Rows）は 1 でも、読む行数は表の全体
        scan = {"Node Type": "Seq Scan", "Parallel Aware": True, "Relation Name": "orders", "Schema": "public",
                "Startup Cost": 0.0, "Total Cost": 12561.33, "Plan Rows": 1, "Filter": "(note = 'x'::text)"}
        gather = {"Node Type": "Gather", "Workers Planned": 2, "Startup Cost": 1000.0, "Total Cost": 13561.43, "Plan Rows": 1,
                  "Plans": [scan]}
        self.assertEqual(self.pg_rows(gather), 1000000)
        # 索引で少数の行を読む: 返す行数のまま
        index = {"Node Type": "Index Scan", "Relation Name": "orders", "Schema": "public", "Index Cond": "(customer_id = 5)",
                 "Startup Cost": 0.42, "Total Cost": 81.7, "Plan Rows": 20}
        self.assertEqual(self.pg_rows(index), 20)
        # 統計を読めない表を全体で読む計画は、見積もれないので断る
        with self.assertRaises(ops_db.Refuse):
            self.pg_rows(gather, {})

    def test_postgresql_limit_uses_the_fraction_the_planner_expects_to_run(self):
        def limit(child: dict, total: float) -> dict:
            return {"Node Type": "Limit", "Startup Cost": child["Startup Cost"], "Total Cost": total, "Plan Rows": 10, "Plans": [child]}
        backward = {"Node Type": "Index Only Scan", "Relation Name": "orders", "Schema": "public",
                    "Startup Cost": 0.42, "Total Cost": 25980.42, "Plan Rows": 1000000}
        self.assertLess(self.pg_rows(limit(backward, 0.68)), 20)  # ORDER BY id DESC LIMIT 10 は、10 行ほどで止まる
        # 絞り込みのある索引の順の読み込み: 100 行に 1 行が当たるなら、10 行を返すまでに約 1,000 行を読む
        filtered = dict(backward, **{"Node Type": "Index Scan", "Plan Rows": 10000, "Total Cost": 35836.43, "Filter": "(status = 'open')"})
        self.assertAlmostEqual(self.pg_rows(limit(filtered, 36.26)), 1000, delta=10)
        # 並べ替えは下の段を全部読んでから返すので、LIMIT があっても表の全体を読む
        scan = {"Node Type": "Seq Scan", "Relation Name": "orders", "Schema": "public", "Startup Cost": 0.0, "Total Cost": 17353.0,
                "Plan Rows": 1000000}
        sort = {"Node Type": "Sort", "Startup Cost": 38962.64, "Total Cost": 41462.64, "Plan Rows": 1000000, "Plans": [scan]}
        self.assertEqual(self.pg_rows(limit(sort, 38962.67)), 1000000)

    def test_postgresql_parallel_rows_and_two_full_scans(self):
        # Gather の下の Plan Rows は作業プロセス 1 つの分なので、作業プロセスの数 + 1 を掛ける
        index = {"Node Type": "Index Scan", "Parallel Aware": True, "Relation Name": "orders", "Schema": "public",
                 "Index Cond": "(id < 300000)", "Startup Cost": 0.42, "Total Cost": 9000.0, "Plan Rows": 125000}
        gather = {"Node Type": "Gather", "Workers Planned": 2, "Startup Cost": 1000.42, "Total Cost": 10000.0, "Plan Rows": 300000,
                  "Plans": [index]}
        self.assertEqual(self.pg_rows(gather), 375000)
        # 全体を読む表が 2 つあれば、合計で数える
        def scan(name: str) -> dict:
            return {"Node Type": "Seq Scan", "Relation Name": name, "Schema": "public", "Startup Cost": 0.0, "Total Cost": 100.0, "Plan Rows": 5}
        join = {"Node Type": "Hash Join", "Startup Cost": 50.0, "Total Cost": 300.0, "Plan Rows": 5,
                "Plans": [scan("a"), {"Node Type": "Hash", "Startup Cost": 100.0, "Total Cost": 100.0, "Plan Rows": 5, "Plans": [scan("b")]}]}
        self.assertEqual(self.pg_rows(join, {"a": 60000.0, "b": 70000.0}), 130000)

    def mysql_rows(self, block: dict) -> float:
        return max(ops_db.plan_rows_mysql([[json.dumps({"query_block": block})]], ops_db.PROFILES["mysql"]["rows"]))

    def test_mysql_rows_read_per_table(self):
        full = {"table_name": "orders", "rows_examined_per_scan": 996887, "rows_produced_per_join": 99688, "filtered": "10.00",
                "attached_condition": "(note = 'x')"}
        self.assertEqual(self.mysql_rows({"table": full}), 996887)
        # ORDER BY id DESC LIMIT 10: 絞り込みが無ければ、LIMIT で止まる行数（rows_examined_per_scan）
        latest = {"table_name": "orders", "rows_examined_per_scan": 10, "rows_produced_per_join": 996887, "filtered": "100.00"}
        self.assertEqual(self.mysql_rows({"ordering_operation": {"table": latest}}), 10)
        # 絞り込みと LIMIT の組み合わせは、LIMIT が無いものとして数える
        limited = dict(latest, rows_produced_per_join=99688, filtered="10.00", attached_condition="(note = 'x')")
        self.assertAlmostEqual(self.mysql_rows({"ordering_operation": {"table": limited}}), 996880, delta=1)
        # 結合の内側の表は、外側の行数 × 1 回に読む行数（rows_produced_per_join ÷ filtered）
        join = {"nested_loop": [{"table": {"rows_examined_per_scan": 50000, "rows_produced_per_join": 50000, "filtered": "100.00"}},
                                {"table": {"rows_examined_per_scan": 20, "rows_produced_per_join": 100000, "filtered": "10.00",
                                           "attached_condition": "(o.status = 'open')"}}]}
        self.assertEqual(self.mysql_rows(join), 1000000)
        self.assertEqual(self.mysql_rows({"message": "No tables used"}), 0)  # SELECT 1
        self.assertEqual(ops_db.read_plan([[json.dumps({"query_block": {"cost_info": {"query_cost": "120.50"}}})]],
                                          ops_db.PROFILES["mysql"]["cost"]), [120.5])
        # JSON の新しい形（query_block が無い）は、keys の最大の値
        new = [[json.dumps({"operation": "Filter", "estimated_rows": 1.0, "inputs": [{"operation": "Table scan", "estimated_rows": 996887.0}]})]]
        self.assertEqual(max(ops_db.plan_rows_mysql(new, ops_db.PROFILES["mysql"]["rows"])), 996887)

    def mssql_rows(self, *ops: str) -> List[float]:
        xml = '<ShowPlanXML><StmtSimple StatementSubTreeCost="0.25">%s</StmtSimple></ShowPlanXML>' % "".join(ops)
        return ops_db.plan_rows_mssql([[xml]], ops_db.PROFILES["mssql"]["rows"])

    def test_mssql_rows_read_per_operator(self):
        # 絞り込みのある全体の読み込み: 返す行数は 1 でも、読む行数（EstimatedRowsRead）は 100 万
        self.assertEqual(max(self.mssql_rows('<RelOp EstimateRows="1.0003" EstimatedRowsRead="1e+06" PhysicalOp="Clustered Index Scan">')), 1000000)
        # TOP 10 … ORDER BY id DESC: 途中で止まる割合（EstimateRows ÷ EstimateRowsWithoutRowGoal）を掛ける
        self.assertEqual(max(self.mssql_rows(
            '<RelOp EstimateRows="10" PhysicalOp="Top">',
            '<RelOp EstimateRows="10" EstimateRowsWithoutRowGoal="1e+06" EstimatedRowsRead="1e+06" PhysicalOp="Clustered Index Scan">')), 10)
        self.assertAlmostEqual(max(self.mssql_rows(
            '<RelOp EstimateRows="10" EstimateRowsWithoutRowGoal="10017.1" EstimatedRowsRead="1e+06" PhysicalOp="Clustered Index Scan">')),
            998, delta=1)
        # 結合の内側で繰り返す段は、回数を掛ける
        self.assertEqual(max(self.mssql_rows('<RelOp EstimateRows="20" EstimatedRowsRead="20" EstimateRebinds="99" EstimateRewinds="0">')), 2000)
        self.assertEqual(self.mssql_rows(), [0.0])  # 表を読まない文（SELECT 1）
        self.assertEqual(ops_db.plan_rows_mssql([["not a plan"]], ops_db.PROFILES["mssql"]["rows"]), [])
        self.assertEqual(ops_db.read_plan([['<StmtSimple StatementSubTreeCost="0.25">']], ops_db.PROFILES["mssql"]["cost"]), [0.25])

    def test_permission_errors_say_which_privilege_is_needed(self):
        # エラーの文は、実物の製品とドライバー（psycopg2、pymysql、pymssql）が返したもの
        for product, text, word in (
                ("mssql", "(262, b\"SHOWPLAN permission denied in database 'app'.DB-Lib error message 20018", "GRANT SHOWPLAN"),
                ("mssql", "(297, b'The user does not have permission to perform this action.DB-Lib", "VIEW SERVER STATE"),
                ("mysql", "(1227, 'Access denied; you need (at least one of) the PROCESS privilege(s) for this operation')", "GRANT PROCESS"),
                ("mysql", "(1227, 'Access denied; you need (at least one of) the SUPER, REPLICATION CLIENT privilege(s)", "REPLICATION CLIENT"),
                ("mysql", "(1142, \"SELECT command denied to user 'ops_ro'@'192.168.117.1' for table 'data_lock_waits'\")", "performance_schema"),
                ("mysql", "(1142, \"SELECT command denied to user 'ops_ro'@'192.168.117.1' for table 'secret_t'\")", "GRANT SELECT"),
                ("postgresql", "(psycopg2.errors.InsufficientPrivilege) permission denied for table secret_t", "GRANT SELECT")):
            session = ops_db.Session.__new__(ops_db.Session)
            session.profile = ops_db.PROFILES[product]
            self.assertIn(word, session.advice(text) or "", text)
            self.assertIsNone(session.advice("syntax error at or near"))

    def test_timeout_and_lock_errors_match_the_real_messages(self):
        # エラーの文は、実物の製品とドライバーが、上限で打ち切ったときに返したもの
        for product, text, kind in (
                ("postgresql", "(psycopg2.errors.QueryCanceled) canceling statement due to statement timeout", "timeout"),
                ("postgresql", "(psycopg2.errors.LockNotAvailable) canceling statement due to lock timeout", "lock"),
                ("mysql", "(pymysql.err.OperationalError) (3024, 'Query execution was interrupted, maximum statement execution time exceeded')", "timeout"),
                ("mysql", "(pymysql.err.OperationalError) (1205, 'Lock wait timeout exceeded; try restarting transaction')", "lock"),
                ("mssql", "(pymssql.exceptions.OperationalError) (20047, b'DB-Lib error message 20003, severity 6:\\nTDS server connection timed out", "timeout"),
                ("mssql", "(pymssql.exceptions.OperationalError) (1222, b'Lock request time out period exceeded.DB-Lib error message 20018", "lock"),
                ("postgresql", "relation \"nothere\" does not exist", "other")):
            session = ops_db.Session.__new__(ops_db.Session)
            session.profile = ops_db.PROFILES[product]
            self.assertEqual(session.kind_of(Exception(text)), kind, text)

    def test_status_privilege_checks_are_read_only_statements(self):
        for name in ("postgresql", "mssql"):
            check = ops_db.PROFILES[name]["status_privilege"]
            self.assertEqual(ops_db.check_sql(check["sql"]), [], name)
            self.assertIn("権限を足すのは人", check["advice"])


class Registry(TempDirMixin, unittest.TestCase):
    """73・75: ひな形の登録と承認（DB につながない所）"""

    SQL = "SELECT id, status FROM orders WHERE status = :status"

    def test_register_numbers_templates(self):
        store = {"templates": []}
        first, state = ops_db.register(store, self.SQL, "postgresql", "滞留の確認", READS)
        self.assertEqual((first["id"], state, first["approvals"]), ("Q001", "new", {}))
        second, _state = ops_db.register(store, "SELECT id FROM orders WHERE id = :id", "postgresql", "1 件の確認", READS)
        self.assertEqual(second["id"], "Q002")

    def test_same_template_with_other_values_or_spacing_is_the_same(self):
        store = {"templates": []}
        first, _state = ops_db.register(store, self.SQL, "postgresql", "滞留の確認", READS)
        ops_db.approve(store, "Q001", "main", "山田")
        again, state = ops_db.register(store, "  SELECT id, status\n  FROM orders\n  WHERE status = :status ;", "postgresql", None, None)
        self.assertIs(again, first)
        self.assertEqual(state, "same")
        self.assertEqual(again["approvals"]["main"]["by"], "山田")
        self.assertEqual(len(store["templates"]), 1)
        # 製品が違えば、別のひな形
        other, _state = ops_db.register(store, self.SQL, "mysql", "滞留の確認", READS)
        self.assertEqual(other["id"], "Q002")

    def test_new_template_needs_purpose_and_reads(self):
        with self.assertRaises(ops_db.Refuse):
            ops_db.register({"templates": []}, self.SQL, "postgresql", None, None)

    def test_changed_purpose_removes_approval(self):
        store = {"templates": []}
        ops_db.register(store, self.SQL, "postgresql", "滞留の確認", READS)
        ops_db.approve(store, "Q001", "stg", "山田")
        ops_db.approve(store, "Q001", "main", "山田")
        entry, state = ops_db.register(store, self.SQL, "postgresql", "別の目的", READS)
        self.assertEqual(state, "changed")
        self.assertEqual(entry["approvals"], {})  # どの接続先の承認も外す
        self.assertEqual(set(entry["revoked"]), {"stg", "main"})

    def test_approve_writes_who_and_when_once(self):
        store = {"templates": []}
        ops_db.register(store, self.SQL, "postgresql", "滞留の確認", READS)
        entry, written = ops_db.approve(store, "Q001", "stg", "山田")
        self.assertTrue(written)
        self.assertEqual(entry["approvals"]["stg"]["by"], "山田")
        self.assertRegex(entry["approvals"]["stg"]["at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        _entry, written = ops_db.approve(store, "Q001", "stg", "佐藤")
        self.assertFalse(written)
        self.assertEqual(entry["approvals"]["stg"]["by"], "山田")
        with self.assertRaises(ops_db.Refuse):
            ops_db.approve(store, "Q009", "stg", "山田")

    def test_approval_is_per_target(self):
        # 検証の接続先での承認は、本番の接続先での承認にならない
        store = {"templates": []}
        entry, _state = ops_db.register(store, self.SQL, "postgresql", "滞留の確認", READS)
        ops_db.approve(store, "Q001", "stg", "山田")
        self.assertEqual(set(ops_db.approvals(entry)), {"stg"})
        ops_db.approve(store, "Q001", "main", "佐藤")
        self.assertEqual({name: item["by"] for name, item in ops_db.approvals(entry).items()}, {"stg": "山田", "main": "佐藤"})
        ops_db.revoke(entry, "stg", "実行時間の上限で打ち切られた")
        self.assertEqual(set(ops_db.approvals(entry)), {"main"})  # 外すのも接続先ごと
        self.assertEqual(ops_db.revoked(entry)["stg"]["reason"], "実行時間の上限で打ち切られた")
        ops_db.approve(store, "Q001", "stg", "山田")
        self.assertNotIn("revoked", entry)

    def test_approval_without_target_is_not_an_approval(self):
        # 接続先を持たない古い形の承認（approval）は、どの接続先の承認としても扱わない
        entry = {"id": "Q001", "sql": self.SQL, "approval": {"by": "山田", "at": "2026-12-13T10:00:00+09:00"}}
        self.assertEqual(ops_db.approvals(entry), {})

    def test_parse_params(self):
        self.assertEqual(ops_db.parse_params(["a=x=y", "n:int=5", "f:float=1.5"], ["a", "n", "f"]), {"a": "x=y", "n": 5, "f": 1.5})
        for items, names in ((["a=1"], ["a", "b"]), (["a=1", "b=2"], ["a"]), (["n:int=x"], ["n"]), (["a"], ["a"])):
            with self.assertRaises(ops_db.Refuse):
                ops_db.parse_params(items, names)

    def test_limits_default_and_override(self):
        write(self.tmp, ops_db.TARGETS, json.dumps({"databases": {
            "main": {"env": "本番", "url_env": "X"},
            "stg": {"env": "検証", "url_env": "Y", "limits": {"fetch_rows": 10}},
            "bad": {"env": "本番", "url_env": "Z", "limits": {"fetch_rows": 0}}}}))
        self.assertEqual(ops_db.load_target(self.tmp, "main")["limits"],
                         {"rows_estimate": 100000, "timeout_sec": 30, "lock_wait_sec": 3, "fetch_rows": 1000})
        self.assertEqual(ops_db.load_target(self.tmp, "stg")["limits"]["fetch_rows"], 10)
        for name in ("bad", "unknown"):
            with self.assertRaises(ops_db.Refuse):
                ops_db.load_target(self.tmp, name)


class Project(TempDirMixin):
    """接続先の登録と SQLite のファイルを持つプロジェクトを作る"""

    def setUp(self):
        super().setUp()
        self.db = self.tmp / "data.sqlite"
        conn = sqlite3.connect(str(self.db))
        conn.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, status TEXT, note TEXT)")
        conn.executemany("INSERT INTO orders VALUES (?, ?, ?)",
                         [(i, "open" if i % 2 else "done", "n%d" % i) for i in range(1, 21)])
        conn.commit()
        conn.close()
        self.url = "sqlite:///%s" % self.db
        write(self.tmp, ops_db.TARGETS, json.dumps({"databases": {
            "main": {"env": "検証", "url_env": URL_ENV},
            "small": {"env": "本番", "url_env": URL_ENV, "limits": {"rows_estimate": 5}},
            "few": {"env": "検証", "url_env": URL_ENV, "limits": {"fetch_rows": 3}},
            "quick": {"env": "検証", "url_env": URL_ENV, "limits": {"timeout_sec": 1}},
        }}, ensure_ascii=False))

    def run_ops(self, *args: str, env: Optional[Dict[str, str]] = None) -> Tuple[int, str]:
        return run_script("ops_db.py", list(args), cwd=self.tmp, extra_env=dict({URL_ENV: self.url}, **(env or {})))

    def templates(self) -> List[dict]:
        return json.loads((self.tmp / ops_db.TEMPLATES).read_text(encoding="utf-8"))["templates"]

    def put_template(self, sql: str, approved: bool) -> None:
        store = {"templates": []}
        ops_db.register(store, sql, "sqlite", "テスト", READS)
        if approved:
            ops_db.approve(store, "Q001", "main", "山田")
        ops_db.save_templates(self.tmp, store)

    def count(self) -> int:
        conn = sqlite3.connect(str(self.db))
        try:
            return conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        finally:
            conn.close()


class CommandsWithoutDatabase(Project, unittest.TestCase):
    """DB につながずに決まること"""

    def test_usage_without_arguments(self):
        code, out = self.run_ops()
        self.assertEqual(code, 1)
        self.assertIn("使用方法", out)

    def test_unregistered_database_is_refused(self):
        code, out = self.run_ops("propose", "--db", "other", "--sql", "SELECT 1", "--purpose", "x", "--reads", "orders:id")
        self.assertEqual(code, 1)
        self.assertIn("登録されていない", out)
        self.assertIn("直し方", out)

    def test_run_of_unapproved_template_is_refused(self):
        self.put_template("SELECT id FROM orders WHERE id = :id", approved=False)
        code, out = self.run_ops("run", "Q001", "--db", "main", "--out", "out.json", "--param", "id:int=1")
        self.assertEqual(code, 1)
        self.assertIn("承認されていない", out)
        self.assertIn("approve Q001 --db main --by", out)
        self.assertFalse((self.tmp / "out.json").exists())

    def test_run_on_another_target_is_refused_as_unapproved(self):
        # 承認は接続先ごと。main で承認したひな形を small（本番）で実行しようとすると、未承認として断り、承認の求め方を出す
        self.put_template("SELECT id FROM orders WHERE id = :id", approved=True)
        code, out = self.run_ops("run", "Q001", "--db", "small", "--out", "out.json", "--param", "id:int=1")
        self.assertEqual(code, 1, out)
        for text in ("接続先 small（本番）では承認されていない", "main での承認はこの接続先には使えない",
                     "propose --db small", "approve Q001 --db small --by"):
            self.assertIn(text, out)
        self.assertFalse((self.tmp / "out.json").exists())

    def test_run_of_unknown_number_is_refused(self):
        code, out = self.run_ops("run", "Q005", "--db", "main", "--out", "out.json")
        self.assertEqual(code, 1)
        self.assertIn("登録されていない", out)

    def test_approve_and_list(self):
        self.put_template("SELECT id FROM orders WHERE id = :id", approved=False)
        code, out = self.run_ops("list")
        self.assertEqual(code, 0)
        self.assertIn("Q001 [sqlite] 未承認", out)
        code, out = self.run_ops("approve", "Q001", "--db", "main", "--by", "山田")
        self.assertEqual(code, 0, out)
        self.assertIn("接続先 main（検証）での承認を書いた", out)
        self.assertEqual(self.templates()[0]["approvals"], {"main": self.templates()[0]["approvals"]["main"]})
        self.assertEqual(self.templates()[0]["approvals"]["main"]["by"], "山田")
        code, out = self.run_ops("list")
        self.assertIn("Q001 [sqlite] 承認済みの接続先: main（山田", out)
        # 接続先か承認者が無い・登録に無い接続先は、承認を書かない
        for args in (("approve", "Q001"), ("approve", "Q001", "--by", "山田"), ("approve", "Q001", "--db", "small"),
                     ("approve", "Q001", "--db", "other", "--by", "山田")):
            code, out = self.run_ops(*args)
            self.assertEqual(code, 1, out)
        self.assertEqual(set(self.templates()[0]["approvals"]), {"main"})

    def test_text_inspection_refuses_before_connecting(self):
        # SQLAlchemy が無くても、文字の検査で落ちる文は終了コード 1 で落ちる
        code, out = self.run_ops("propose", "--db", "main", "--sql", "DELETE FROM orders", "--purpose", "x", "--reads", "orders:id",
                                 env={"PYTHONPATH": str(self.no_sqlalchemy())})
        self.assertEqual(code, 1, out)
        self.assertIn("文字の検査で通さなかった", out)
        self.assertIn("DB のアカウントの権限", out)

    def test_check_subcommand(self):
        code, out = self.run_ops("check", "--product", "postgresql", "--sql", "SELECT id FROM orders WHERE id = :id")
        self.assertEqual(code, 0, out)
        self.assertIn("値の名前: id", out)
        code, out = self.run_ops("check", "--product", "postgresql", "--sql", "SELECT pg_sleep(5)")
        self.assertEqual(code, 1)

    def test_profile_cannot_replace_a_built_in_product(self):
        write(self.tmp, "profile.json", json.dumps({"postgresql": {"explain": {"statement": "EXPLAIN ANALYZE {sql}"},
                                                                    "rows": {"format": "json", "keys": []}}}))
        code, out = self.run_ops("list", "--profile", "profile.json")
        self.assertEqual(code, 1)
        self.assertIn("置き換えられない", out)

    def test_profile_adds_a_product(self):
        write(self.tmp, "profile.json", json.dumps({"db2": {
            "explain": {"statement": "EXPLAIN {sql}"}, "rows": {"format": "regex", "pattern": "rows=([0-9]+)"},
            "deny": [["\\bSLEEP\\b", "待つ"]]}}))
        code, out = self.run_ops("check", "--product", "db2", "--sql", "SELECT SLEEP FROM t", "--profile", "profile.json")
        self.assertEqual(code, 1)
        self.assertIn("待つ", out)
        write(self.tmp, "broken.json", json.dumps({"db2": {"explain": {"statement": "EXPLAIN"}, "rows": {"format": "json"}}}))
        code, out = self.run_ops("list", "--profile", "broken.json")
        self.assertEqual(code, 1)
        self.assertIn("形が違う", out)

    def no_sqlalchemy(self) -> Path:
        """SQLAlchemy が入っていない環境の代わりに、読み込むと失敗する同名のパッケージを置く"""
        write(self.tmp, "stub/sqlalchemy/__init__.py", "raise ImportError('no sqlalchemy')\n")
        return self.tmp / "stub"

    def test_missing_sqlalchemy_prints_how_to_install_and_exits_2(self):
        stub = {"PYTHONPATH": str(self.no_sqlalchemy())}
        self.put_template("SELECT id FROM orders WHERE id = :id", approved=True)
        for args in (("propose", "--db", "main", "--sql", "SELECT id FROM orders", "--purpose", "x", "--reads", "orders:id"),
                     ("run", "Q001", "--db", "main", "--out", "out.json", "--param", "id:int=1"),
                     ("status", "sizes", "--db", "main")):
            code, out = self.run_ops(*args, env=stub)
            self.assertEqual(code, 2, out)
            self.assertIn("pip install sqlalchemy", out)
            self.assertIn("psycopg2", out)
            self.assertNotIn("Traceback", out)
        # DB につながないサブコマンドは、SQLAlchemy が無くても動く
        code, out = self.run_ops("list", env=stub)
        self.assertEqual(code, 0, out)


@unittest.skipUnless(HAS_SQLALCHEMY, "SQLAlchemy が入っていない")
class WithSqlite(Project, unittest.TestCase):
    """SQLite のファイルに対して、登録から実行までを通す"""

    SQL = "SELECT id, status FROM orders WHERE status = :status ORDER BY id"

    def propose(self, sql: str, *params: str, db: str = "main") -> Tuple[int, str]:
        args = ["propose", "--db", db, "--sql", sql, "--purpose", "滞留している注文を確かめる", "--reads", "orders:id,status"]
        for param in params:
            args += ["--param", param]
        return self.run_ops(*args)

    def test_what_is_printed_in_the_approval_request(self):
        code, out = self.run_ops("propose", "--db", "main", "--sql", self.SQL, "--purpose", "滞留を確かめる", "--what", "未処理の注文の番号と状態",
                                 "--reads", "orders:id,status", "--param", "status=open")
        self.assertEqual(code, 0, out)
        self.assertIn("- 何を読むか: 未処理の注文の番号と状態。表と項目の名前は orders（id, status）。実行の前の見積もりでは、読む行数は 20 行", out)

    def test_propose_approve_run(self):
        code, out = self.propose(self.SQL, "status=open")
        self.assertEqual(code, 0, out)
        for text in ("ひな形 Q001 を未承認で登録した", "目的: 滞留している注文を確かめる", "読む表と項目: orders（id, status）",
                     "見積もりの行数: 20 行（上限 100,000 行）", "実行時間 30 秒、ロック待ち 3 秒、受け取る行数 1,000 行",
                     "### 確認のお願い: データベースを読む SQL（ひな形 Q001）", "- 何を読むか: ", "- なぜ読むか: ", "- 接続先: main（検証",
                     "- SQL と今回の値: ", "- 守る仕組み: ", "- 残ること: ", "----- ここまで -----", "approve Q001 --db main --by"):
            self.assertIn(text, out)
        self.assertNotIn(str(self.db), out)  # 接続文字列を出力しない
        entry = self.templates()[0]
        self.assertEqual(entry["approvals"], {})
        self.assertEqual((entry["product"], entry["reads"], entry["last_estimate"]["rows"]), ("sqlite", READS, 20))

        code, out = self.run_ops("run", "Q001", "--db", "main", "--out", "out/result.json", "--param", "status=open")
        self.assertEqual(code, 1)
        self.assertIn("承認されていない", out)

        self.assertEqual(self.run_ops("approve", "Q001", "--db", "main", "--by", "山田")[0], 0)
        code, out = self.run_ops("run", "Q001", "--db", "main", "--out", "out/result.json", "--param", "status=open")
        self.assertEqual(code, 0, out)
        self.assertIn("受け取った行数: 10 行", out)
        self.assertIn("結果の場所: out/result.json", out)
        self.assertNotIn("n1", out)  # 行の中身は標準出力に出さない
        result = json.loads((self.tmp / "out/result.json").read_text(encoding="utf-8"))
        self.assertEqual((result["columns"], result["row_count"], result["truncated"]), (["id", "status"], 10, False))
        self.assertEqual(result["rows"][0], [1, "open"])

    def test_other_values_use_the_same_template_and_keep_approval(self):
        self.propose(self.SQL, "status=open")
        self.run_ops("approve", "Q001", "--db", "main", "--by", "山田")
        code, out = self.run_ops("propose", "--db", "main", "--sql", self.SQL.replace(" FROM", "\n  FROM"), "--param", "status=done")
        self.assertEqual(code, 0, out)
        self.assertIn("ひな形 Q001 は登録済み", out)
        self.assertEqual(len(self.templates()), 1)
        self.assertEqual(self.templates()[0]["approvals"]["main"]["by"], "山田")
        code, out = self.run_ops("run", "Q001", "--db", "main", "--out", "r.json", "--param", "status=done")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads((self.tmp / "r.json").read_text(encoding="utf-8"))["rows"][0], [2, "done"])

    def test_values_are_bound_not_embedded(self):
        self.propose(self.SQL, "status=open")
        self.run_ops("approve", "Q001", "--db", "main", "--by", "山田")
        code, out = self.run_ops("run", "Q001", "--db", "main", "--out", "r.json", "--param", "status=open' OR '1'='1")
        self.assertEqual(code, 0, out)
        self.assertIn("受け取った行数: 0 行", out)
        code, out = self.run_ops("run", "Q001", "--db", "main", "--out", "r.json")
        self.assertEqual(code, 1)
        self.assertIn("合わない", out)

    def test_fetch_rows_are_cut(self):
        self.propose(self.SQL, "status=open", db="few")
        self.run_ops("approve", "Q001", "--db", "few", "--by", "山田")
        code, out = self.run_ops("run", "Q001", "--db", "few", "--out", "r.json", "--param", "status=open")
        self.assertEqual(code, 0, out)
        self.assertIn("受け取った行数: 3 行（上限の 3 行で打ち切った", out)
        result = json.loads((self.tmp / "r.json").read_text(encoding="utf-8"))
        self.assertEqual((result["row_count"], result["truncated"], len(result["rows"])), (3, True, 3))

    def test_writing_statements_are_refused(self):
        for sql in ("DELETE FROM orders", "UPDATE orders SET status = 'x'", "INSERT INTO orders VALUES (99, 'x', 'y')",
                    "SELECT 1; DELETE FROM orders", "WITH x AS (SELECT 1) DELETE FROM orders"):
            code, out = self.propose(sql)
            self.assertEqual(code, 1, out)
            self.assertIn("文字の検査で通さなかった", out)
        self.assertFalse((self.tmp / ops_db.TEMPLATES).exists())
        self.assertEqual(self.count(), 20)

    def test_hand_written_approved_writing_template_is_refused_at_run(self):
        # 登録のファイルを手で書き換えて承認を付けても、実行の前の検査で落ちる
        ops_db.save_templates(self.tmp, {"templates": [{
            "id": "Q001", "sql": "DELETE FROM orders", "purpose": "x", "reads": READS, "product": "sqlite",
            "approvals": {"main": {"by": "山田", "at": "2026-12-13T10:00:00+09:00"}}, "last_estimate": None}]})
        code, out = self.run_ops("run", "Q001", "--db", "main", "--out", "r.json")
        self.assertEqual(code, 1, out)
        self.assertIn("文字の検査で通さなかった", out)
        self.assertEqual(self.count(), 20)

    def test_connection_is_read_only(self):
        # 文字の検査を外しても、読むだけの設定（PRAGMA query_only）で書き換えは失敗する
        target = ops_db.load_target(self.tmp, "main")
        import os
        os.environ[URL_ENV] = self.url
        try:
            with ops_db.Session(target, ops_db.PROFILES) as session:
                with self.assertRaises(Exception):
                    session.fetch("DELETE FROM orders", {}, 1)
        finally:
            del os.environ[URL_ENV]
        self.assertEqual(self.count(), 20)

    def test_estimate_over_limit_is_refused_at_propose(self):
        code, out = self.propose(self.SQL, "status=open", db="small")
        self.assertEqual(code, 1, out)
        self.assertIn("見積もりの行数が上限を超えたので、登録しない: 20 行（上限 5 行）", out)
        self.assertIn("直し方", out)
        self.assertFalse((self.tmp / ops_db.TEMPLATES).exists())
        # 主キーで 1 件を読むひな形は、全体を読まないので通る
        code, out = self.propose("SELECT id, status FROM orders WHERE id = :id", "id:int=3", db="small")
        self.assertEqual(code, 0, out)
        self.assertIn("絞る前の表の行数: orders は 20 行。上限 5 行", out)

    def test_unknown_rows_are_not_shown_as_zero(self):
        # 索引で絞る SQL は、読む行数が実行計画に出ない。承認する人に「0 行」と見せない
        code, out = self.propose("SELECT id, status FROM orders WHERE id > :id", "id:int=3")
        self.assertEqual(code, 0, out)
        request = out.split("----- ここから -----\n")[1]
        self.assertIn("読む行数は見積もれない", request)
        self.assertIn("orders は 20 行", request)
        self.assertNotRegex(request, r"(?<!\d)0 行")
        # 全体を読む表と、索引で絞る表がある
        code, out = self.propose("SELECT a.id FROM orders a JOIN orders b ON b.id = a.id WHERE a.status = :status", "status=open")
        self.assertEqual(code, 0, out)
        self.assertNotRegex(out.split("----- ここから -----\n")[1], r"(?<!\d)0 行")
        self.assertIn("見積もれない", out)
        # 全体を読むだけの SQL は、これまでどおり行数を出す
        code, out = self.propose(self.SQL, "status=open")
        self.assertIn("見積もりの行数: 20 行（上限 100,000 行）", out)

    def test_estimate_over_limit_is_refused_at_run(self):
        self.propose(self.SQL, "status=open")
        self.run_ops("approve", "Q001", "--db", "small", "--by", "山田")
        code, out = self.run_ops("run", "Q001", "--db", "small", "--out", "r.json", "--param", "status=open")
        self.assertEqual(code, 1, out)
        self.assertIn("見積もりの行数が上限を超えたので、実行しない", out)
        self.assertFalse((self.tmp / "r.json").exists())
        entry = self.templates()[0]
        self.assertEqual(entry["approvals"]["small"]["by"], "山田")  # 上限で実行しなかっただけなら、承認は外さない
        self.assertEqual((entry["last_estimate"]["db"], entry["last_estimate"]["limit"]), ("small", 5))

    def test_timeout_removes_approval(self):
        sql = "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c WHERE x < :n) SELECT count(*) FROM c"
        code, out = self.run_ops("propose", "--db", "quick", "--sql", sql, "--purpose", "時間の上限の確かめ",
                                 "--reads", "orders:id", "--param", "n:int=10")
        self.assertEqual(code, 0, out)
        self.run_ops("approve", "Q001", "--db", "quick", "--by", "山田")
        self.run_ops("approve", "Q001", "--db", "main", "--by", "山田")
        code, out = self.run_ops("run", "Q001", "--db", "quick", "--out", "r.json", "--param", "n:int=100000000000")
        self.assertEqual(code, 1, out)
        self.assertIn("実行時間の上限（1 秒）で打ち切られた", out)
        self.assertIn("接続先 quick での承認を外した", out)
        entry = self.templates()[0]
        self.assertEqual(set(entry["approvals"]), {"main"})  # 外すのは、打ち切られた接続先での承認だけ
        self.assertIn("打ち切られた", entry["revoked"]["quick"]["reason"])
        code, out = self.run_ops("run", "Q001", "--db", "quick", "--out", "r.json", "--param", "n:int=10")
        self.assertEqual(code, 1)
        self.assertIn("承認されていない", out)
        self.assertIn("承認を外した理由", out)

    def test_status_needs_no_approval(self):
        code, out = self.run_ops("status", "sizes", "--db", "main")
        self.assertEqual(code, 0, out)
        self.assertIn("orders", out)
        code, out = self.run_ops("status", "sizes", "--db", "main", "--out", "s.json")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads((self.tmp / "s.json").read_text(encoding="utf-8"))["results"][0]["row_count"], 1)
        code, out = self.run_ops("status", "locks", "--db", "main")
        self.assertEqual(code, 1)
        self.assertIn("状態を見る SQL が無い", out)
        code, out = self.run_ops("status", "everything", "--db", "main")
        self.assertEqual(code, 1)
        self.assertIn("connections", out)

    def test_empty_url_env_and_broken_url(self):
        code, out = self.run_ops("status", "sizes", "--db", "main", env={URL_ENV: ""})
        self.assertEqual(code, 1)
        self.assertIn("環境変数 %s が空" % URL_ENV, out)
        code, out = self.run_ops("status", "sizes", "--db", "main", env={URL_ENV: "oracle://scott:tiger-secret@host/db"})
        self.assertEqual(code, 1, out)
        self.assertIn("製品 oracle の設定が無い", out)
        self.assertNotIn("tiger-secret", out)

    def test_driver_without_a_time_limit_is_refused(self):
        # サーバー側に実行時間の上限の文が無い製品は、上限を入れられるドライバーでだけ実行する
        code, out = self.run_ops("status", "sizes", "--db", "main", env={URL_ENV: "mssql+aioodbc://u:pw-secret-1@127.0.0.1/app"})
        self.assertEqual(code, 1, out)
        self.assertIn("実行時間の上限を入れられないので、実行しない", out)
        self.assertIn("mssql+pymssql://", out)
        self.assertNotIn("pw-secret-1", out)


if __name__ == "__main__":
    unittest.main()
