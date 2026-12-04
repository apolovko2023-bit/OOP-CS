# Звіт до роботи

**Тема:** Інтеграційне тестування  
**Мета роботи:** Навчитися писати інтеграційні тести для Flask-застосунку: перевіряти взаємодію вебмаршруту, бази даних SQLite та файлової системи (JSON-файл) без використання mock-об'єктів, із застосуванням тимчасових ресурсів (`tmp_path`).  
**Виконала:** Половко Аліна, КН-42

---

## Виконання роботи

### Завдання 1. Підготовка

Перейшли до папки прикладу та встановили Flask і pytest.

**Команди:**

```bash
cd example/testing/04_integration_testing
pip install flask pytest
# або, якщо проєкт на Poetry
poetry add --group dev flask pytest
```

У папці створили два файли: `app.py` (застосунок) і `test_app.py` (тести).

> **Скріншот встановлення залежностей:**

![alt text](image.png)
---

### Завдання 2. Опис застосунку (`app.py`)

Застосунок працює так: користувач надсилає HTTP-запит, Flask-маршрут зберігає завдання в базі SQLite, після чого список усіх завдань експортується у JSON-файл.

Основні функції та маршрути:

| Елемент | Призначення |
|---|---|
| `init_db(db_path)` | створює таблицю `tasks` у SQLite |
| `get_tasks(db_path)` | повертає всі завдання, відсортовані за `id` |
| `export_tasks(db_path, json_path)` | записує завдання з бази у JSON-файл |
| `read_export(json_path)` | читає JSON-файл; якщо файла немає, повертає `[]`; якщо JSON пошкоджений, викидає `ValueError` |
| `GET /tasks` | повертає список завдань (статус `200`) |
| `POST /tasks` | створює завдання (статус `201`); без `title` повертає `400` |
| `DELETE /tasks/<int:task_id>` | видаляє завдання (статус `200`); якщо його немає, повертає `404` |

Шляхи до бази та JSON-файла передаються в `create_app(db_path, export_path)` як параметри, тому в тестах їх можна замінити на тимчасові.

Маршрут створення завдання:

```python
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
```

> **Скріншот коду `app.py`:**

![alt text](image-1.png)
---

### Завдання 3. Fixtures для тимчасових ресурсів

Щоб тести не змінювали робочі дані, використали вбудовану fixture `tmp_path`: вона створює тимчасову папку, яка автоматично видаляється після тесту. Усередині неї створюються окрема база `test.db` і окремий файл `tasks.json`.

```python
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
```

`app.test_client()` — це тестовий клієнт Flask: він надсилає запити без запуску справжнього сервера. Функція `db_rows` напряму читає таблицю SQLite, щоб перевірити фактичний запис, а не лише відповідь сервера.



---

### Завдання 4. Тестування вебзастосунку

Перевірили статуси `200`, `201`, `400` та вміст JSON-відповіді.

```python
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
```

У тесті `test_create_task_without_title` перевіряється ще й те, що після помилки `400` нічого не потрапило в базу і JSON-файл не створено.

> **Скріншот коду тестів вебзастосунку:**

![alt text](image-2.png)
---

### Завдання 5. Тестування бази даних

Перевірили створення таблиці `tasks` та порядок записів у базі після створення двох завдань (⭐).

```python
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
```



---

### Завдання 6. Тестування файлів

Перевірили запис завдань у JSON-файл, експорт порожнього списку (⭐), читання пошкодженого JSON-файла (⭐) та відсутнього файла.

```python
def test_export_tasks_writes_json(client, paths):
    db_path, export_path = paths
    client.post("/tasks", json={"title": "Задача А"})

    tasks = export_tasks(db_path, export_path)

    assert tasks == [{"id": 1, "title": "Задача А"}]
    assert read_export(export_path) == tasks


def test_export_empty_list(paths):  # ⭐
    db_path, export_path = paths
    init_db(db_path)

    export_tasks(db_path, export_path)

    assert json.loads(export_path.read_text(encoding="utf-8")) == []
    assert read_export(export_path) == []


def test_read_export_corrupted_json(paths):  # ⭐
    _, export_path = paths
    export_path.write_text("{ це не json", encoding="utf-8")

    with pytest.raises(ValueError):
        read_export(export_path)


def test_read_export_missing_file(paths):
    _, export_path = paths
    assert read_export(export_path) == []
```

---

### Завдання 7. Маршрут `DELETE` та його інтеграційний тест (🔥)

Додали маршрут `DELETE /tasks/<int:task_id>`. Він видаляє запис із бази, після чого перезаписує JSON-файл. Якщо завдання з таким `id` немає, повертається `404`.

```python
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
```

Тести:

```python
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
```

Тест `test_delete_task` перевіряє видалення і з бази SQLite, і з JSON-файла.



---

## Результати виконання та пояснення

**Команди запуску тестів:**

* `pip install flask pytest` — встановлення залежностей;
* `pytest -v` — запуск усіх тестів у розширеному режимі;
* `pytest test_app.py::test_create_task -v` — запуск одного тесту.

**Результат запуску з `-v`:**

```text
============================================================ test session starts ============================================================
platform win32 -- Python 3.12.6, pytest-9.1.1, pluggy-1.7.0 -- D:\OOP\install\Scripts\python.exe
cachedir: .pytest_cache
rootdir: D:\OOP
configfile: pyproject.toml
plugins: anyio-4.13.0
collected 12 items

test_app.py::test_list_tasks_empty PASSED                                                                                              [  8%]
test_app.py::test_create_task PASSED                                                                                                   [ 16%]
test_app.py::test_create_task_without_title PASSED                                                                                     [ 25%]
test_app.py::test_create_task_empty_title PASSED                                                                                       [ 33%]
test_app.py::test_init_db_creates_table PASSED                                                                                         [ 41%]
test_app.py::test_two_tasks_order_in_db PASSED                                                                                         [ 50%]
test_app.py::test_export_tasks_writes_json PASSED                                                                                      [ 58%]
test_app.py::test_export_empty_list PASSED                                                                                             [ 66%]
test_app.py::test_read_export_corrupted_json PASSED                                                                                    [ 75%]
test_app.py::test_read_export_missing_file PASSED                                                                                      [ 83%]
test_app.py::test_delete_task PASSED                                                                                                   [ 91%]
test_app.py::test_delete_missing_task PASSED                                                                                           [100%]

============================================================ 12 passed in 0.82s =============================================================
```

> **Скріншот результату `pytest -v` у терміналі:**

![alt text](image-3.png)

### Які компоненти взаємодіють у кожному тесті

| Тест | Компоненти, що взаємодіють |
|---|---|
| `test_list_tasks_empty` | Flask-маршрут `GET /tasks` + SQLite |
| `test_create_task` | Flask-маршрут `POST /tasks` + SQLite + JSON-файл |
| `test_create_task_without_title` | Flask-маршрут (помилка `400`) + SQLite + файлова система (файл не створюється) |
| `test_create_task_empty_title` | Flask-маршрут (помилка `400`) |
| `test_init_db_creates_table` | `init_db` + SQLite |
| `test_two_tasks_order_in_db` | Flask-маршрут + SQLite |
| `test_export_tasks_writes_json` | SQLite + JSON-файл |
| `test_export_empty_list` | SQLite + JSON-файл |
| `test_read_export_corrupted_json` | файлова система (пошкоджений JSON) |
| `test_read_export_missing_file` | файлова система (файла немає) |
| `test_delete_task` | Flask-маршрут `DELETE` + SQLite + JSON-файл |
| `test_delete_missing_task` | Flask-маршрут `DELETE` (статус `404`) |

У жодному тесті немає mock-об'єктів: використовуються справжня база SQLite і справжня файлова система в тимчасовій папці `tmp_path`.

### Перевірки HTTP-відповіді, SQLite та JSON-файла

Усі три перевірки виконано в тесті `test_create_task` (див. завдання 4):

* **HTTP-відповідь:** перевіряється статус `201` (завдання створено) та JSON `{"id": 1, "title": "Вивчити pytest"}`.
* **SQLite:** тест відкриває тимчасову базу й виконує запит `SELECT id, title FROM tasks`. Перевіряється, що в таблиці є рядок `(1, "Вивчити pytest")`.
* **JSON-файл:** тест читає файл `tasks.json` і перевіряє, що в ньому той самий запис, що і в базі.

Ці самі три перевірки виконуються і в `test_delete_task`: статус `200`, у базі лишився один запис, у JSON-файлі лишився один запис.

### Додаткова ручна перевірка

Для наочності запустили сервер командою `python app.py`, надіслали запит і перевірили результат у базі та файлі.

**1. Запит до сервера (перевірка HTTP-відповіді):**

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/tasks -ContentType "application/json" -Body '{"title": "Learn pytest"}'
```

> **Скріншот відповіді сервера (статус `201`, `id`, `title`):**

![alt text](image-4.png)

**2. Перевірка запису в SQLite:**

```powershell
python -c "import sqlite3; print(sqlite3.connect('tasks.db').execute('SELECT id, title FROM tasks').fetchall())"
```

> **Скріншот запису в таблиці `tasks`:**

![alt text](image-5.png)

**3. Перевірка JSON-файла:**

```powershell
Get-Content tasks.json
```

> **Скріншот вмісту `tasks.json`:**

![alt text](image-6.png)
### Юніт-тест, інтеграційний тест та системний тест

| Тип тесту | Що перевіряє | Приклад із цієї роботи |
|---|---|---|
| Юніт-тест | одну функцію ізольовано | `test_init_db_creates_table`, `test_read_export_corrupted_json` |
| Інтеграційний тест | спільну роботу кількох компонентів | `test_create_task`: маршрут + SQLite + JSON-файл |
| Системний тест | програму майже так, як її використовує кінцевий користувач | ручна перевірка: запуск `python app.py` і надсилання запиту |

Важливо: у тестах не використовують робочу базу даних. Для кожного тесту створюються тимчасові ресурси (`tmp_path`), тому реальні дані не змінюються.

---

## Висновок

У ході лабораторної роботи було протестовано невеликий Flask-застосунок, який зберігає завдання в SQLite та експортує їх у JSON-файл. Розроблено набір із 12 інтеграційних тестів.

Мету роботи досягнуто: ми навчилися перевіряти повний сценарій від HTTP-запиту до збережених даних, використовувати тестовий клієнт Flask без запуску справжнього сервера, працювати з тимчасовими ресурсами через `tmp_path` та перевіряти не лише відповідь сервера, а й фактичний запис у SQLite і вміст JSON-файла.

Під час виконання роботи отримано нові знання про:

* різницю між юніт-тестами та інтеграційними тестами: інтеграційний тест не замінює базу даних і файлову систему mock-об'єктами;
* те, що перевірки статусу відповіді недостатньо: треба переконатися, що дані справді збереглися в базі та файлі;
* перевірку помилкових ситуацій: запит без `title` (`400`), порожній список, пошкоджений JSON, видалення неіснуючого завдання (`404`).

Виконано також додаткові завдання: тест порожнього списку та пошкодженого JSON, тест порядку двох завдань у базі, тест POST без `title`, маршрут `DELETE` з інтеграційним тестом. Усі завдання виконано в повному обсязі, усі 12 тестів пройшли успішно.