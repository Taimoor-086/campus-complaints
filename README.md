# Campus Complaint System

Flask web application connected to **XAMPP MySQL** (with automatic SQLite fallback for unit tests).

## XAMPP MySQL + VS Code Setup
1. **Start MySQL in XAMPP**:
   - Open **XAMPP Control Panel** and click **Start** next to **MySQL** (port `3306`, user `root`, empty password).
   - *(Optional)* Open `http://localhost/phpmyadmin` — the `campus_complaints` database and tables are created automatically the first time you run `app.py` (or you can import `schema_mysql.sql`).
2. **Install dependencies**:
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. **Run in VS Code**:
   - Open this folder in VS Code.
   - Press **F5** (or open **Run and Debug** → **Run Campus Complaints (XAMPP MySQL)**), or run in the VS Code terminal:
     ```powershell
     python app.py
     ```
   - Open http://127.0.0.1:5000 in your browser.

### Environment Variables (optional)
Defaults match standard XAMPP:
- `DB_ENGINE=mysql` (set `DB_ENGINE=sqlite` to use local `complaints.db`)
- `MYSQL_HOST=127.0.0.1`
- `MYSQL_PORT=3306`
- `MYSQL_USER=root`
- `MYSQL_PASSWORD=`
- `MYSQL_DB=campus_complaints`

## Login (demo accounts)
| Role | Login ID | Password |
|---|---|---|
| Admin | `admin` | `admin123` |
| Student | `student1` | `student123` |
| Student | `student2` | `student123` |

## Tests
```powershell
python test_app.py -v
```

## Files
- `app.py`: routes, rules, and XAMPP MySQL / SQLite database layer
- `schema_mysql.sql`: MySQL tables for XAMPP (`campus_complaints`)
- `schema.sql`: SQLite schema (used by `test_app.py`)
- `templates/`, `static/style.css`: web pages and design
- `.vscode/launch.json`, `.vscode/settings.json`: VS Code Run & Debug setup
- `test_app.py`: 5 automated test cases
