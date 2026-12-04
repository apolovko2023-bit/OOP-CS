import json
import sqlite3

import pytest

from app import create_app, export_tasks, init_db, read_export


@pytest.fixture
def paths(tmp_path):
    """Тимчасові база та JSON-файл (видаляються автоматично)."""
    return tmp_path / "test.db", tmp_path / "tasks.json"


@pytest.fixture
def client(paths):
    db_path, export_path = paths
    app = create_app(db_path, export_path)
    app.config["TESTING"] = True
    return app.test_client()


def db_rows(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT id, title FROM tasks ORDER BY id").fetchall()
    finally:
        conn.close()


# ---------- Тестування вебзастосунку ----------

def test_list_tasks_empty(client):
    response = client.get("/tasks")
    assert response.status_code == 200
    assert response.get_json() == []


def test_create_task(client, paths):
    db_path, export_path = paths

    response = client.post("/tasks", json={"title": "Вивчити pytest"})

    # 1) HTTP-відповідь
    assert response.status_code == 201
    assert response.get_json() == {"id": 1, "title": "Вивчити pytest"}

    # 2) SQLite
    assert db_rows(db_path) == [(1, "Вивчити pytest")]

    # 3) JSON-файл
    assert json.loads(export_path.read_text(encoding="utf-8")) == [
        {"id": 1, "title": "Вивчити pytest"}
    ]

def test_create_task_without_title(client, paths):  # ⭐
    db_path, export_path = paths

    response = client.post("/tasks", json={})

    assert response.status_code == 400
    assert "error" in response.get_json()
    assert db_rows(db_path) == []
    assert not export_path.exists()


def test_create_task_empty_title(client):
    response = client.post("/tasks", json={"title": "   "})
    assert response.status_code == 400


# ---------- Тестування бази даних ----------

def test_init_db_creates_table(tmp_path):
    db_path = tmp_path / "new.db"
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    finally:
        conn.close()
    assert ("tasks",) in tables


def test_two_tasks_order_in_db(client, paths):  # ⭐
    db_path, _ = paths

    client.post("/tasks", json={"title": "Перше"})
    client.post("/tasks", json={"title": "Друге"})

    assert db_rows(db_path) == [(1, "Перше"), (2, "Друге")]
    assert [t["title"] for t in client.get("/tasks").get_json()] == ["Перше", "Друге"]


# ---------- Тестування файлів ----------

def test_export_tasks_writes_json(client, paths):
    db_path, export_path = paths
    client.post("/tasks", json={"title": "Задача А"})

    tasks = export_tasks(db_path, export_path)

    assert tasks == [{"id": 1, "title": "Задача А"}]
    assert read_export(export_path) == tasks


def test_export_empty_list(paths):  # ⭐ порожній список
    db_path, export_path = paths
    init_db(db_path)

    export_tasks(db_path, export_path)

    assert json.loads(export_path.read_text(encoding="utf-8")) == []
    assert read_export(export_path) == []


def test_read_export_corrupted_json(paths):  # ⭐ пошкоджений JSON
    _, export_path = paths
    export_path.write_text("{ це не json", encoding="utf-8")

    with pytest.raises(ValueError):
        read_export(export_path)


def test_read_export_missing_file(paths):
    _, export_path = paths
    assert read_export(export_path) == []


# ---------- DELETE ----------

def test_delete_task(client, paths):  # 🔥
    db_path, export_path = paths
    client.post("/tasks", json={"title": "Залишити"})
    client.post("/tasks", json={"title": "Видалити"})

    response = client.delete("/tasks/2")

    assert response.status_code == 200
    assert response.get_json() == {"deleted": 2}
    # база
    assert db_rows(db_path) == [(1, "Залишити")]
    # JSON-файл
    assert json.loads(export_path.read_text(encoding="utf-8")) == [
        {"id": 1, "title": "Залишити"}
    ]


def test_delete_missing_task(client):
    response = client.delete("/tasks/999")
    assert response.status_code == 404