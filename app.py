import json
import os
import secrets
import sqlite3
from datetime import datetime
from hashlib import pbkdf2_hmac
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / 'biblioteca.db'
PUBLIC_DIR = BASE_DIR / 'public'
SESSION_COOKIE = 'session_id'
SESSIONS = {}


def hash_password(password: str, salt: bytes | None = None) -> str:
  salt = salt or os.urandom(16)
  digest = pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100_000)
  return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
  salt_hex, digest_hex = stored.split(':')
  check = hash_password(password, bytes.fromhex(salt_hex))
  return check.split(':')[1] == digest_hex


def get_db() -> sqlite3.Connection:
  conn = sqlite3.connect(DB_PATH)
  conn.row_factory = sqlite3.Row
  conn.execute('PRAGMA foreign_keys = ON')
  return conn


def init_db() -> None:
  conn = get_db()
  conn.executescript(
      '''
      CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL UNIQUE,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
      );

      CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE
      );

      CREATE TABLE IF NOT EXISTS books (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        isbn TEXT NOT NULL UNIQUE,
        publication_year INTEGER NOT NULL,
        description TEXT NOT NULL,
        cover_url TEXT,
        category_id INTEGER NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (category_id) REFERENCES categories(id)
      );

      CREATE TABLE IF NOT EXISTS authors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE
      );

      CREATE TABLE IF NOT EXISTS book_authors (
        book_id INTEGER NOT NULL,
        author_id INTEGER NOT NULL,
        PRIMARY KEY (book_id, author_id),
        FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
        FOREIGN KEY (author_id) REFERENCES authors(id)
      );

      CREATE TABLE IF NOT EXISTS reservations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        book_id INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        canceled_at TEXT,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (book_id) REFERENCES books(id)
      );
      '''
  )

  category_names = [
      'Livros de Saúde', 'Engenharias', 'Sociais', 'Ação', 'Terror', 'Drama',
      'Ficção', 'Ciência', 'Artigos Científicos'
  ]
  for name in category_names:
    conn.execute('INSERT OR IGNORE INTO categories(name) VALUES (?)', (name,))

  columns = [row['name'] for row in conn.execute('PRAGMA table_info(books)')]
  if 'cover_url' not in columns:
    conn.execute('ALTER TABLE books ADD COLUMN cover_url TEXT')

  conn.commit()
  conn.close()


class Handler(BaseHTTPRequestHandler):
  def _read_json(self):
    content_len = int(self.headers.get('Content-Length', 0))
    raw = self.rfile.read(content_len) if content_len else b'{}'
    return json.loads(raw.decode('utf-8') or '{}')

  def _send_json(self, status, payload, cookie=None):
    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    self.send_response(status)
    self.send_header('Content-Type', 'application/json; charset=utf-8')
    self.send_header('Content-Length', str(len(body)))
    if cookie:
      self.send_header('Set-Cookie', cookie.OutputString())
    self.end_headers()
    self.wfile.write(body)

  def _serve_static(self, path):
    file_path = PUBLIC_DIR / (path.strip('/') or 'index.html')
    if file_path.is_dir():
      file_path = file_path / 'index.html'
    if not file_path.exists() or not file_path.resolve().is_file() or PUBLIC_DIR not in file_path.resolve().parents:
      self.send_error(404)
      return

    ctype = 'text/plain; charset=utf-8'
    if file_path.suffix == '.html':
      ctype = 'text/html; charset=utf-8'
    elif file_path.suffix == '.css':
      ctype = 'text/css; charset=utf-8'
    elif file_path.suffix == '.js':
      ctype = 'application/javascript; charset=utf-8'

    content = file_path.read_bytes()
    self.send_response(200)
    self.send_header('Content-Type', ctype)
    self.send_header('Content-Length', str(len(content)))
    self.end_headers()
    self.wfile.write(content)

  def _session_user(self):
    cookie_header = self.headers.get('Cookie')
    if not cookie_header:
      return None
    cookie = SimpleCookie()
    cookie.load(cookie_header)
    sid = cookie.get(SESSION_COOKIE)
    if not sid:
      return None
    return SESSIONS.get(sid.value)

  def _require_auth(self):
    user = self._session_user()
    if not user:
      self._send_json(401, {'error': 'Não autenticado.'})
      return None
    return user

  def do_GET(self):
    parsed = urlparse(self.path)
    path = parsed.path

    if path == '/api/me':
      return self._send_json(200, {'user': self._session_user()})

    if path == '/api/categories':
      if not self._require_auth():
        return
      conn = get_db()
      rows = [dict(r) for r in conn.execute('SELECT id, name FROM categories ORDER BY name')]
      conn.close()
      return self._send_json(200, rows)

    if path == '/api/books':
      if not self._require_auth():
        return
      conn = get_db()
      books = [dict(r) for r in conn.execute(
          '''SELECT b.id, b.title, b.isbn, b.publication_year AS publicationYear, b.description,
                    b.cover_url AS coverUrl,
                    c.id AS categoryId, c.name AS categoryName
             FROM books b JOIN categories c ON c.id = b.category_id ORDER BY b.created_at DESC''')]
      authors = [dict(r) for r in conn.execute(
          'SELECT ba.book_id AS bookId, a.name FROM book_authors ba JOIN authors a ON a.id = ba.author_id')]
      conn.close()
      grouped = {}
      for a in authors:
        grouped.setdefault(a['bookId'], []).append(a['name'])
      for b in books:
        b['authors'] = grouped.get(b['id'], [])
      return self._send_json(200, books)

    if path == '/api/reservations':
      user = self._require_auth()
      if not user:
        return
      conn = get_db()
      rows = [dict(r) for r in conn.execute(
          '''SELECT r.id, r.status, r.created_at AS createdAt, r.canceled_at AS canceledAt,
                    b.id AS bookId, b.title, b.isbn, c.name AS categoryName
             FROM reservations r JOIN books b ON b.id = r.book_id
             JOIN categories c ON c.id = b.category_id
             WHERE r.user_id = ? ORDER BY r.created_at DESC''', (user['id'],))]
      conn.close()
      return self._send_json(200, rows)

    return self._serve_static(path)

  def do_POST(self):
    path = urlparse(self.path).path
    data = self._read_json()

    if path == '/api/auth/register':
      full_name = str(data.get('fullName', '')).strip()
      email = str(data.get('email', '')).strip().lower()
      password = str(data.get('password', ''))
      if not full_name or not email or not password:
        return self._send_json(400, {'error': 'Nome completo, e-mail e senha são obrigatórios.'})
      if len(password) < 6:
        return self._send_json(400, {'error': 'A senha deve ter no mínimo 6 caracteres.'})
      conn = get_db()
      try:
        cur = conn.execute('INSERT INTO users(full_name, email, password_hash) VALUES(?,?,?)',
                           (full_name, email, hash_password(password)))
        conn.commit()
      except sqlite3.IntegrityError:
        conn.close()
        return self._send_json(409, {'error': 'Nome completo ou e-mail já cadastrado.'})
      conn.close()
      sid = secrets.token_hex(24)
      user = {'id': cur.lastrowid, 'fullName': full_name, 'email': email}
      SESSIONS[sid] = user
      cookie = SimpleCookie()
      cookie[SESSION_COOKIE] = sid
      cookie[SESSION_COOKIE]['path'] = '/'
      cookie[SESSION_COOKIE]['httponly'] = True
      return self._send_json(201, {'message': 'Cadastro realizado com sucesso.'}, cookie[SESSION_COOKIE])

    if path == '/api/auth/login':
      full_name = str(data.get('fullName', '')).strip()
      email = str(data.get('email', '')).strip().lower()
      password = str(data.get('password', ''))
      if not password or (not full_name and not email):
        return self._send_json(400, {'error': 'Informe email (ou nome) e senha.'})
      conn = get_db()
      if email:
        row = conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
      else:
        row = conn.execute('SELECT * FROM users WHERE full_name = ?', (full_name,)).fetchone()
      conn.close()
      if not row or not verify_password(password, row['password_hash']):
        return self._send_json(401, {'error': 'Credenciais inválidas.'})
      sid = secrets.token_hex(24)
      user = {'id': row['id'], 'fullName': row['full_name'], 'email': row['email']}
      SESSIONS[sid] = user
      cookie = SimpleCookie()
      cookie[SESSION_COOKIE] = sid
      cookie[SESSION_COOKIE]['path'] = '/'
      cookie[SESSION_COOKIE]['httponly'] = True
      return self._send_json(200, {'message': 'Login realizado com sucesso.'}, cookie[SESSION_COOKIE])

    if path == '/api/auth/logout':
      cookie_header = self.headers.get('Cookie')
      if cookie_header:
        cookie = SimpleCookie(); cookie.load(cookie_header)
        sid = cookie.get(SESSION_COOKIE)
        if sid and sid.value in SESSIONS:
          del SESSIONS[sid.value]
      return self._send_json(200, {'message': 'Logout realizado com sucesso.'})

    if path == '/api/books':
      user = self._require_auth()
      if not user:
        return
      title = str(data.get('title', '')).strip()
      isbn = str(data.get('isbn', '')).strip()
      year = data.get('publicationYear')
      description = str(data.get('description', '')).strip()
      cover_url = str(data.get('coverUrl') or '').strip() or None
      category_id = data.get('categoryId')
      authors = data.get('authors', [])
      if not title or not isbn or not year or not description or not category_id or not isinstance(authors, list) or not authors:
        return self._send_json(400, {'error': 'Todos os campos do livro são obrigatórios e deve haver pelo menos um autor.'})
      authors = [str(a).strip() for a in authors if str(a).strip()]
      if not authors:
        return self._send_json(400, {'error': 'Informe autores válidos.'})
      conn = get_db()
      try:
        cur = conn.execute('INSERT INTO books(title, isbn, publication_year, description, cover_url, category_id) VALUES(?,?,?,?,?,?)',
                           (title, isbn, int(year), description, cover_url, int(category_id)))
        book_id = cur.lastrowid
        for name in authors:
          row = conn.execute('SELECT id FROM authors WHERE name = ?', (name,)).fetchone()
          if not row:
            conn.execute('INSERT INTO authors(name) VALUES(?)', (name,))
            row = conn.execute('SELECT id FROM authors WHERE name = ?', (name,)).fetchone()
          conn.execute('INSERT OR IGNORE INTO book_authors(book_id, author_id) VALUES(?,?)', (book_id, row['id']))
        conn.commit()
      except sqlite3.IntegrityError:
        conn.close()
        return self._send_json(409, {'error': 'ISBN já cadastrado.'})
      conn.close()
      return self._send_json(201, {'message': 'Livro cadastrado com sucesso.'})

    if path == '/api/reservations':
      user = self._require_auth()
      if not user:
        return
      book_id = data.get('bookId')
      if not book_id:
        return self._send_json(400, {'error': 'Livro é obrigatório para reservar.'})
      conn = get_db()
      book = conn.execute('SELECT id FROM books WHERE id = ?', (int(book_id),)).fetchone()
      if not book:
        conn.close(); return self._send_json(404, {'error': 'Livro não encontrado.'})
      active = conn.execute('SELECT id FROM reservations WHERE user_id = ? AND book_id = ? AND status = "active"',
                            (user['id'], int(book_id))).fetchone()
      if active:
        conn.close(); return self._send_json(409, {'error': 'Você já possui uma reserva ativa para este livro.'})
      conn.execute('INSERT INTO reservations(user_id, book_id, status) VALUES(?, ?, "active")',
                   (user['id'], int(book_id)))
      conn.commit(); conn.close()
      return self._send_json(201, {'message': 'Reserva realizada com sucesso.'})

    self.send_error(404)

  def do_PATCH(self):
    path = urlparse(self.path).path
    if path.startswith('/api/reservations/') and path.endswith('/cancel'):
      user = self._require_auth()
      if not user:
        return
      reservation_id = int(path.split('/')[3])
      conn = get_db()
      row = conn.execute('SELECT * FROM reservations WHERE id = ? AND user_id = ?',
                         (reservation_id, user['id'])).fetchone()
      if not row:
        conn.close(); return self._send_json(404, {'error': 'Reserva não encontrada.'})
      if row['status'] == 'canceled':
        conn.close(); return self._send_json(409, {'error': 'Reserva já está cancelada.'})
      conn.execute('UPDATE reservations SET status = "canceled", canceled_at = ? WHERE id = ?',
                   (datetime.utcnow().isoformat(), reservation_id))
      conn.commit(); conn.close()
      return self._send_json(200, {'message': 'Reserva cancelada com sucesso.'})

    self.send_error(404)


def run():
  init_db()
  host, port = '0.0.0.0', 3000
  server = ThreadingHTTPServer((host, port), Handler)
  print(f'Servidor rodando em http://localhost:{port}')
  server.serve_forever()


if __name__ == '__main__':
  run()
