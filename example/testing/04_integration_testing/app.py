import json
import sqlite3
from contextlib import closing
from pathlib import Path

from flask import Flask, jsonify, request  # type: ignore[import-not-found]


def get_connection(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path):
    """Створює таблицю tasks, якщо її ще немає."""
    with closing(get_connection(db_path)) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS tasks ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "title TEXT NOT NULL)"
        )
        conn.commit()


def get_tasks(db_path):
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute("SELECT id, title FROM tasks ORDER BY id").fetchall()
    return [dict(row) for row in rows]


def export_tasks(db_path, json_path):
    """Записує всі завдання з бази у JSON-файл."""
    tasks = get_tasks(db_path)
    Path(json_path).write_text(
        json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return tasks


def read_export(json_path):
    """Читає JSON-файл. Немає файла -> []; пошкоджений JSON -> ValueError."""
    path = Path(json_path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError("Пошкоджений JSON-файл") from exc
    if not isinstance(data, list):
        raise ValueError("Очікувався список завдань")
    return data


def create_app(db_path, export_path):
    app = Flask(__name__)
    app.config["DB_PATH"] = str(db_path)
    app.config["EXPORT_PATH"] = str(export_path)
    init_db(db_path)

    @app.get("/tasks")
    def list_tasks():
        return jsonify(get_tasks(app.config["DB_PATH"])), 200

    @app.post("/tasks")
    def create_task():
        data = request.get_json(silent=True) or {}
        title = data.get("title")
        if not isinstance(title, str) or not title.strip():
            return jsonify({"error": "title is required"}), 400

        with closing(get_connection(app.config["DB_PATH"])) as conn:
            cur = conn.execute("INSERT INTO tasks (title) VALUES (?)", (title.strip(),))
            conn.commit()
            task_id = cur.lastrowid

        export_tasks(app.config["DB_PATH"], app.config["EXPORT_PATH"])
        return jsonify({"id": task_id, "title": title.strip()}), 201

    @app.delete("/tasks/<int:task_id>")
    def delete_task(task_id):
        with closing(get_connection(app.config["DB_PATH"])) as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            conn.commit()
            deleted = cur.rowcount

        if deleted == 0:
            return jsonify({"error": "task not found"}), 404

        export_tasks(app.config["DB_PATH"], app.config["EXPORT_PATH"])
        return jsonify({"deleted": task_id}), 200

    return app


if __name__ == "__main__":
    create_app("tasks.db", "tasks.json").run(debug=True)