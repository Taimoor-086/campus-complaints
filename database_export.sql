BEGIN TRANSACTION;
CREATE TABLE categories (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE
);
INSERT INTO "categories" VALUES(1,'Classroom');
INSERT INTO "categories" VALUES(2,'Laboratory');
INSERT INTO "categories" VALUES(3,'Furniture');
INSERT INTO "categories" VALUES(4,'Electricity');
INSERT INTO "categories" VALUES(5,'Internet');
CREATE TABLE complaints (
  id INTEGER PRIMARY KEY,
  student_id INTEGER NOT NULL REFERENCES users(id),
  category_id INTEGER NOT NULL REFERENCES categories(id),
  location TEXT NOT NULL,
  description TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'Pending'
    CHECK (status IN ('Pending','In Progress','Resolved','Rejected')),
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE status_history (
  id INTEGER PRIMARY KEY,
  complaint_id INTEGER NOT NULL REFERENCES complaints(id),
  old_status TEXT,
  new_status TEXT NOT NULL,
  remark TEXT,
  changed_by INTEGER NOT NULL REFERENCES users(id),
  changed_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE users (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  login_id TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('student','admin'))
);
INSERT INTO "users" VALUES(1,'Admin','admin','pbkdf2:sha256:1000000$e5cps23mpodl34wd$6f9a2065935182a0c67cb5282135ac6c10a27a1f3ce9f1e754c1679a4ae07fb1','admin');
INSERT INTO "users" VALUES(2,'Student A','student1','pbkdf2:sha256:1000000$cbbchKX0hYKr1Csy$4e49508c593733a2eda951184cc944ece582d4bf8ac28a6c4c71a63074c6ae7a','student');
INSERT INTO "users" VALUES(3,'Student B','student2','pbkdf2:sha256:1000000$mRc7AfUB4leKONg8$2e12a68fecb3a32eb9505590539c3d416629e9bb9b32a0045280ccdf95c9de96','student');
COMMIT;
