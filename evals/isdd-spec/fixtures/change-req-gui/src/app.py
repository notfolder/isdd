import sqlite3


def render_list(conn: sqlite3.Connection, error: str = "") -> str:
    rows = conn.execute("SELECT id, title, status FROM todo ORDER BY id").fetchall()
    items = "".join(
        f"<tr><td>{title}</td><td>{'完了' if status == 'done' else '未完了'}</td>"
        + ("" if status == "done" else f"<td><form method='post' action='/todos/{todo_id}/complete'><button>完了にする</button></form></td>")
        + "</tr>"
        for todo_id, title, status in rows
    )
    return f"<h1>やることリスト</h1><form method='post' action='/todos'><input name='title'><button>登録</button></form><p>{error}</p><table>{items}</table>"


def create_todo(conn: sqlite3.Connection, title: str) -> str:
    if not 1 <= len(title) <= 100:
        return "件名を入れてください"
    conn.execute("INSERT INTO todo (title, status, created_at) VALUES (?, 'open', datetime('now'))", (title,))
    conn.commit()
    return ""


def complete_todo(conn: sqlite3.Connection, todo_id: int) -> None:
    conn.execute("UPDATE todo SET status = 'done' WHERE id = ?", (todo_id,))
    conn.commit()
