#!/usr/bin/env python3
import http.server
import socketserver
import os
import urllib.parse
from html import escape
import base64
import re

PORT = 8888
MAX_FILE_SIZE = 50 * 1024 * 1024

USERNAME = "admin"
PASSWORD = "1234"

def check_auth(headers):
    auth = headers.get('Authorization')
    if not auth:
        return False
    if not auth.startswith('Basic '):
        return False
    try:
        encoded = auth.split(' ')[1]
        decoded = base64.b64decode(encoded).decode('utf-8')
        login, pwd = decoded.split(':', 1)
        return login == USERNAME and pwd == PASSWORD
    except:
        return False

def sanitize_filename(filename):
    new_name = re.sub(r'[^\w\.\-]', '_', filename)
    new_name = re.sub(r'_+', '_', new_name)
    return new_name

class RetroServer(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        # === Все ресурсы WebNES (css, js, images, shaders, index.html) ===
        if path.startswith('/resources/WebNES/'):
            rel_path = path[len('/resources/WebNES/'):]
            if '..' in rel_path or rel_path.startswith('/'):
                self.send_error(403, "Forbidden")
                return
            full_path = os.path.join('resources', 'WebNES', rel_path)
            if os.path.exists(full_path) and os.path.isfile(full_path):
                ext = os.path.splitext(full_path)[1].lower()
                mime_map = {
                    '.js': 'application/javascript',
                    '.css': 'text/css',
                    '.html': 'text/html',
                    '.png': 'image/png',
                    '.jpg': 'image/jpeg',
                    '.gif': 'image/gif',
                    '.svg': 'image/svg+xml',
                    '.json': 'application/json',
                    '.xml': 'application/xml',
                }
                mime = mime_map.get(ext, 'application/octet-stream')
                self.send_response(200)
                self.send_header('Content-type', mime)
                self.end_headers()
                with open(full_path, 'rb') as f:
                    self.wfile.write(f.read())
                return
            else:
                self.send_error(404)
                return

        # === Игры ===
        if path.startswith('/games/'):
            rel_path = path[len('/games/'):]
            if '..' in rel_path or rel_path.startswith('/'):
                self.send_error(403, "Forbidden")
                return
            full_path = os.path.join('games', rel_path)
            if os.path.exists(full_path) and os.path.isfile(full_path):
                ext = os.path.splitext(full_path)[1].lower()
                mime_map = {
                    '.nes': 'application/octet-stream',
                    '.jsdos': 'application/octet-stream',
                    '.swf': 'application/x-shockwave-flash',
                }
                mime = mime_map.get(ext, 'application/octet-stream')
                self.send_response(200)
                self.send_header('Content-type', mime)
                self.end_headers()
                with open(full_path, 'rb') as f:
                    self.wfile.write(f.read())
                return
            else:
                self.send_error(404)
                return

        # === Аутентификация ===
        if not check_auth(self.headers):
            self.send_response(401)
            self.send_header('WWW-Authenticate', 'Basic realm="Retro Games"')
            self.end_headers()
            try:
                self.wfile.write(b'Access denied')
            except (BrokenPipeError, ConnectionAbortedError):
                pass
            return

        # === Главная ===
        if path in ('/', '/index.html'):
            self.send_html_page(self.get_main_page())
            return

        # === NES ===
        if path in ('/nes', '/nes.html'):
            games = self.list_files('games/nes', '.nes')
            self.send_html_page(self.get_nes_page(games))
            return

        # === DOS ===
        if path in ('/dos', '/dos.html'):
            games = self.list_files('games/dos', '.jsdos')
            self.send_html_page(self.get_category_page('DOS', games, 'dos'))
            return

        # === Flash ===
        if path in ('/flash', '/flash.html'):
            current_path = query.get('path', [''])[0]
            if '..' in current_path or current_path.startswith('/'):
                self.send_error(400, "Invalid path")
                return
            self.send_html_page(self.get_flash_browser_page(current_path))
            return

        # === Плеер NES ===
        if path == '/play_nes':
            if 'gameUrl' not in query:
                self.send_error(400, "Missing gameUrl parameter")
                return
            raw_path = query['gameUrl'][0]
            file_name = urllib.parse.unquote(raw_path)
            # Разрешаем только имя файла без слешей
            if '..' in file_name or '/' in file_name or '\\' in file_name:
                self.send_error(400, "Invalid path")
                return
            full_path = os.path.join('games', 'nes', file_name)
            if not os.path.exists(full_path) or not os.path.isfile(full_path):
                self.send_error(404, f"NES ROM not found: {file_name}")
                return
            self.send_html_page(self.get_nes_player(file_name))
            return

        # === Плееры DOS/Flash ===
        if path == '/play_dos':
            if 'file' not in query:
                self.send_error(400, "Missing file parameter")
                return
            raw_path = query['file'][0]
            file_path = urllib.parse.unquote(raw_path)
            if '..' in file_path:
                self.send_error(400, "Invalid path")
                return
            full_path = os.path.join('games/dos', file_path)
            if not os.path.exists(full_path) or not os.path.isfile(full_path):
                self.send_error(404, f"DOS bundle not found: {file_path}")
                return
            self.send_html_page(self.get_dos_player(file_path))
            return

        if path == '/play_flash':
            if 'file' not in query:
                self.send_error(400, "Missing file parameter")
                return
            raw_path = query['file'][0]
            file_path = urllib.parse.unquote(raw_path)
            if '..' in file_path:
                self.send_error(400, "Invalid path")
                return
            full_path = os.path.join('games/flash', file_path)
            if not os.path.exists(full_path) or not os.path.isfile(full_path):
                self.send_error(404, f"SWF not found: {file_path}")
                return
            self.send_html_page(self.get_flash_player(file_path))
            return

        self.send_error(404)

    def do_POST(self):
        if not check_auth(self.headers):
            self.send_response(401)
            self.send_header('WWW-Authenticate', 'Basic realm="Retro Games"')
            self.end_headers()
            try:
                self.wfile.write(b'Access denied')
            except (BrokenPipeError, ConnectionAbortedError):
                pass
            return

        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ('/upload_nes', '/upload_dos', '/upload_flash'):
            category = path.split('_')[1]
            folder_map = {
                'nes': 'games/nes',
                'dos': 'games/dos',
                'flash': 'games/flash'
            }
            ext_map = {
                'nes': '.nes',
                'dos': '.jsdos',
                'flash': '.swf'
            }
            folder = folder_map.get(category)
            ext = ext_map.get(category)
            if not folder or not ext:
                self.send_error(400, "Unknown category")
                return

            content_type = self.headers.get('Content-Type')
            if not content_type or not content_type.startswith('multipart/form-data'):
                self.send_error(400, "Expected multipart/form-data")
                return

            try:
                boundary = content_type.split('boundary=')[1]
            except IndexError:
                self.send_error(400, "Boundary not found")
                return

            content_length = int(self.headers.get('Content-Length', 0))
            if content_length > MAX_FILE_SIZE:
                self.send_error(413, f"File too large (max {MAX_FILE_SIZE//1024//1024} MB)")
                return
            body = self.rfile.read(content_length)

            boundary_bytes = boundary.encode('ascii')
            parts = body.split(b'--' + boundary_bytes)
            file_data = None
            filename = None
            for part in parts:
                if part.startswith(b'\r\n'):
                    part = part[2:]
                if part.endswith(b'\r\n'):
                    part = part[:-2]
                if not part:
                    continue
                if b'Content-Disposition' not in part:
                    continue
                lines = part.split(b'\r\n')
                headers = []
                body_bytes = b''
                for i, line in enumerate(lines):
                    if line.strip() == b'':
                        body_bytes = b'\r\n'.join(lines[i+1:])
                        break
                    headers.append(line)
                for h in headers:
                    if h.startswith(b'Content-Disposition'):
                        if b'filename=' in h:
                            parts2 = h.split(b'filename=')
                            if len(parts2) > 1:
                                fname_part = parts2[1].strip()
                                if fname_part.startswith(b'"') and fname_part.endswith(b'"'):
                                    fname_part = fname_part[1:-1]
                                filename = fname_part.decode('utf-8')
                                break
                if filename:
                    file_data = body_bytes
                    break

            if not file_data or not filename:
                self.send_error(400, "No file uploaded")
                return

            if not filename.lower().endswith(ext):
                self.send_error(400, f"File must have extension {ext}")
                return

            filename = sanitize_filename(filename)

            os.makedirs(folder, exist_ok=True)
            dest_path = os.path.join(folder, filename)
            with open(dest_path, 'wb') as f:
                f.write(file_data)

            self.send_response(303)
            self.send_header('Location', f'/{category}.html')
            self.end_headers()
            return

        else:
            self.send_error(404, "Not Found")

    def list_files(self, folder, extension):
        try:
            files = os.listdir(folder)
            return sorted([f for f in files if f.lower().endswith(extension)])
        except FileNotFoundError:
            return []

    def send_html_page(self, html):
        self.send_response(200)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(html.encode('utf-8'))

    def get_main_page(self):
        return """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Ретро-консоль</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { background: #0a0a0a; font-family: 'Segoe UI', Arial, sans-serif; color: #ddd; padding: 16px; }
        h1 { text-align: center; font-size: 28px; color: #fff; margin: 20px 0; letter-spacing: 2px; }
        .menu { max-width: 800px; margin: 0 auto; display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; }
        .card { display: block; background: linear-gradient(145deg, #1a1a1a, #222); border: 1px solid #333; border-radius: 16px; padding: 32px; text-align: center; text-decoration: none; color: #fff; transition: transform 0.2s, box-shadow 0.2s; }
        .card:hover { transform: scale(1.02); box-shadow: 0 8px 24px rgba(0,0,0,0.6); border-color: #555; }
        .card .title { font-size: 26px; font-weight: bold; margin-bottom: 8px; }
        .card .desc { font-size: 14px; color: #aaa; }
        .footer { text-align: center; font-size: 12px; color: #555; margin-top: 40px; }
        @media (max-width: 600px) { .menu { grid-template-columns: 1fr; } }
    </style>
</head>
<body>
    <h1>РЕТРО-КОНСОЛЬ</h1>
    <div class="menu">
        <a href="nes.html" class="card">
            <div class="title">🎮 NES</div>
            <div class="desc">Игры для Nintendo (Nes) через эмулятор</div>
        </a>
        <a href="dos.html" class="card">
            <div class="title">💾 DOS / PC</div>
            <div class="desc">Классика через локальный js-dos</div>
        </a>
        <a href="flash.html" class="card">
            <div class="title">⚡ FLASH</div>
            <div class="desc">Браузерные игры (.swf) с поддержкой подпапок</div>
        </a>
    </div>
    <div class="footer">Загружай свои игры через веб-интерфейс</div>
</body>
</html>"""

    def get_nes_page(self, games):
        cards_html = ""
        for g in games:
            name = g.replace('.nes', '')
            # Передаём только имя файла (без пути)
            launch_url = f"/play_nes?gameUrl={urllib.parse.quote(g)}"
            cards_html += f"""
            <div class="game-card" data-name="{escape(name.lower())}">
                <span class="game-icon">[NES]</span>
                <div class="game-name">{escape(name)}</div>
                <button class="play-btn" onclick="window.location.href='{launch_url}'">▶ Играть</button>
            </div>
            """

        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>NES игры</title>
    <style>
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{ background: #0a0a0a; font-family: 'Segoe UI', Arial, sans-serif; color: #ddd; padding: 12px; }}
        .header {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; margin-bottom: 20px; }}
        .header h2 {{ font-size: 24px; color: #fff; }}
        .back-btn {{ background: #333; border: none; color: #fff; padding: 8px 18px; border-radius: 20px; cursor: pointer; font-size: 14px; transition: background 0.2s; }}
        .back-btn:hover {{ background: #555; }}
        .controls {{ display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 24px; align-items: center; }}
        .search-input {{ flex: 1; min-width: 180px; padding: 10px 16px; border-radius: 30px; border: 1px solid #444; background: #1a1a1a; color: #fff; font-size: 16px; outline: none; }}
        .search-input:focus {{ border-color: #888; }}
        .upload-form {{ display: flex; gap: 8px; flex-wrap: wrap; }}
        .upload-form input[type="file"] {{ display: none; }}
        .upload-form label {{ background: #2a2a2a; padding: 8px 16px; border-radius: 30px; cursor: pointer; border: 1px solid #444; transition: background 0.2s; }}
        .upload-form label:hover {{ background: #3a3a3a; }}
        .upload-form button {{ background: #3a6ea5; border: none; color: #fff; padding: 8px 20px; border-radius: 30px; cursor: pointer; font-size: 14px; transition: background 0.2s; }}
        .upload-form button:hover {{ background: #4a8ec5; }}
        .game-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 16px; margin-top: 10px; }}
        .game-card {{ background: #161616; border-radius: 12px; padding: 16px; text-align: center; border: 1px solid #2a2a2a; transition: transform 0.2s, border-color 0.2s; }}
        .game-card:hover {{ transform: translateY(-4px); border-color: #555; }}
        .game-icon {{ font-size: 14px; font-weight: bold; color: #888; display: block; margin-bottom: 6px; }}
        .game-name {{ font-size: 14px; font-weight: 500; margin-bottom: 10px; word-break: break-word; }}
        .play-btn {{ background: #2a2a2a; border: none; color: #fff; padding: 6px 14px; border-radius: 20px; cursor: pointer; font-size: 13px; transition: background 0.2s; }}
        .play-btn:hover {{ background: #3a8a5a; }}
        .empty {{ color: #666; text-align: center; padding: 40px; font-size: 18px; }}
        @media (max-width: 600px) {{ .game-grid {{ grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); }} }}
    </style>
</head>
<body>
    <div class="header">
        <h2>🎮 NES игры</h2>
        <button class="back-btn" onclick="window.location.href='index.html'">← Назад</button>
    </div>
    <div class="controls">
        <input type="text" class="search-input" id="searchInput" placeholder="Поиск игры..." oninput="filterGames()">
        <div class="upload-form">
            <form action="/upload_nes" method="post" enctype="multipart/form-data" id="uploadForm">
                <label for="fileInput">Выбрать .nes</label>
                <input type="file" id="fileInput" name="file" accept=".nes" required>
                <button type="submit">Загрузить</button>
            </form>
        </div>
    </div>
    <div class="game-grid" id="gameGrid">
        {cards_html if cards_html else '<div class="empty">Нет игр. Загрузите .nes файлы.</div>'}
    </div>
    <script>
        function filterGames() {{
            const query = document.getElementById('searchInput').value.toLowerCase();
            const cards = document.querySelectorAll('.game-card');
            let visible = 0;
            cards.forEach(card => {{
                const name = card.getAttribute('data-name') || '';
                if (name.includes(query)) {{
                    card.style.display = '';
                    visible++;
                }} else {{
                    card.style.display = 'none';
                }}
            }});
            const grid = document.getElementById('gameGrid');
            const empty = grid.querySelector('.empty');
            if (visible === 0 && !empty) {{
                const msg = document.createElement('div');
                msg.className = 'empty';
                msg.textContent = 'Ничего не найдено';
                grid.appendChild(msg);
            }} else if (visible > 0 && empty) {{
                empty.remove();
            }}
        }}
        document.addEventListener('DOMContentLoaded', function() {{
            document.getElementById('searchInput').focus();
        }});
    </script>
</body>
</html>"""

    def get_nes_player(self, nes_name):
        # Передаём только имя файла (без пути) — index.html сам добавит свой префикс
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
    <title>NES Игра</title>
    <style>
        body {{ margin: 0; overflow: hidden; background: #000; }}
        iframe {{ width: 100vw; height: 100vh; border: none; background: #000; }}
        .back {{ position: absolute; bottom: 20px; left: 20px; z-index: 100; }}
        .back a {{ color: #888; text-decoration: none; font-size: 14px; background: rgba(0,0,0,0.7); padding: 6px 16px; border-radius: 20px; }}
        .back a:hover {{ background: #333; }}
    </style>
</head>
<body>
    <iframe src="/resources/WebNES/index.html?gameUrl={urllib.parse.quote(nes_name)}"></iframe>
    <div class="back"><a href="/nes.html">← Назад к списку</a></div>
</body>
</html>"""

    # === DOS и Flash (краткие версии) ===
    def get_category_page(self, title, games, cat):
        cards_html = ""
        for g in games:
            name = g.replace('.jsdos', '').replace('.swf', '')
            if cat == 'dos':
                launch_url = f"/play_dos?file={urllib.parse.quote(g)}"
            else:
                launch_url = "#"
            cards_html += f"""
            <div class="game-card" data-name="{escape(name.lower())}">
                <span class="game-icon">{'[DOS]' if cat=='dos' else '[SWF]'}</span>
                <div class="game-name">{escape(name)}</div>
                <button class="play-btn" onclick="window.location.href='{launch_url}'">▶ Играть</button>
            </div>
            """
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title} игры</title>
    <style>
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{ background: #0a0a0a; font-family: 'Segoe UI', Arial, sans-serif; color: #ddd; padding: 12px; }}
        .header {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; margin-bottom: 20px; }}
        .header h2 {{ font-size: 24px; color: #fff; }}
        .back-btn {{ background: #333; border: none; color: #fff; padding: 8px 18px; border-radius: 20px; cursor: pointer; font-size: 14px; transition: background 0.2s; }}
        .back-btn:hover {{ background: #555; }}
        .controls {{ display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 24px; align-items: center; }}
        .search-input {{ flex: 1; min-width: 180px; padding: 10px 16px; border-radius: 30px; border: 1px solid #444; background: #1a1a1a; color: #fff; font-size: 16px; outline: none; }}
        .search-input:focus {{ border-color: #888; }}
        .upload-form {{ display: flex; gap: 8px; flex-wrap: wrap; }}
        .upload-form input[type="file"] {{ display: none; }}
        .upload-form label {{ background: #2a2a2a; padding: 8px 16px; border-radius: 30px; cursor: pointer; border: 1px solid #444; transition: background 0.2s; }}
        .upload-form label:hover {{ background: #3a3a3a; }}
        .upload-form button {{ background: #3a6ea5; border: none; color: #fff; padding: 8px 20px; border-radius: 30px; cursor: pointer; font-size: 14px; transition: background 0.2s; }}
        .upload-form button:hover {{ background: #4a8ec5; }}
        .game-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 16px; margin-top: 10px; }}
        .game-card {{ background: #161616; border-radius: 12px; padding: 16px; text-align: center; border: 1px solid #2a2a2a; transition: transform 0.2s, border-color 0.2s; }}
        .game-card:hover {{ transform: translateY(-4px); border-color: #555; }}
        .game-icon {{ font-size: 14px; font-weight: bold; color: #888; display: block; margin-bottom: 6px; }}
        .game-name {{ font-size: 14px; font-weight: 500; margin-bottom: 10px; word-break: break-word; }}
        .play-btn {{ background: #2a2a2a; border: none; color: #fff; padding: 6px 14px; border-radius: 20px; cursor: pointer; font-size: 13px; transition: background 0.2s; }}
        .play-btn:hover {{ background: #3a8a5a; }}
        .empty {{ color: #666; text-align: center; padding: 40px; font-size: 18px; }}
        @media (max-width: 600px) {{ .game-grid {{ grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); }} }}
    </style>
</head>
<body>
    <div class="header">
        <h2>{title}</h2>
        <button class="back-btn" onclick="window.location.href='index.html'">← Назад</button>
    </div>
    <div class="controls">
        <input type="text" class="search-input" id="searchInput" placeholder="Поиск игры..." oninput="filterGames()">
        <div class="upload-form">
            <form action="/upload_{cat}" method="post" enctype="multipart/form-data" id="uploadForm">
                <label for="fileInput">Выбрать файл</label>
                <input type="file" id="fileInput" name="file" accept=".{'.jsdos' if cat=='dos' else '.swf'}" required>
                <button type="submit">Загрузить</button>
            </form>
        </div>
    </div>
    <div class="game-grid" id="gameGrid">
        {cards_html if cards_html else '<div class="empty">Нет игр в этой категории</div>'}
    </div>
    <script>
        function filterGames() {{
            const query = document.getElementById('searchInput').value.toLowerCase();
            const cards = document.querySelectorAll('.game-card');
            let visible = 0;
            cards.forEach(card => {{
                const name = card.getAttribute('data-name') || '';
                if (name.includes(query)) {{
                    card.style.display = '';
                    visible++;
                }} else {{
                    card.style.display = 'none';
                }}
            }});
            const grid = document.getElementById('gameGrid');
            const empty = grid.querySelector('.empty');
            if (visible === 0 && !empty) {{
                const msg = document.createElement('div');
                msg.className = 'empty';
                msg.textContent = 'Ничего не найдено';
                grid.appendChild(msg);
            }} else if (visible > 0 && empty) {{
                empty.remove();
            }}
        }}
        document.addEventListener('DOMContentLoaded', function() {{
            document.getElementById('searchInput').focus();
        }});
    </script>
</body>
</html>"""

    def get_dos_player(self, dos_path):
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
    <title>DOS-игра</title>
    <link rel="stylesheet" href="/resources/js-dos/js-dos.css">
    <style>
        body {{ margin: 0; background: #000; display: flex; justify-content: center; align-items: center; height: 100vh; overflow: hidden; flex-direction: column; }}
        #dos-container {{ width: 100%; height: 100vh; background: #000; }}
        .back {{ position: absolute; bottom: 20px; left: 20px; z-index: 100; }}
        .back a {{ color: #888; text-decoration: none; font-size: 14px; background: rgba(0,0,0,0.7); padding: 6px 16px; border-radius: 20px; }}
        .back a:hover {{ background: #333; }}
    </style>
</head>
<body>
    <div id="dos-container"></div>
    <div class="back"><a href="/dos.html">← Назад к списку</a></div>
    <script src="/resources/js-dos/js-dos.js"></script>
    <script>
        (function() {{
            const container = document.getElementById('dos-container');
            const gameUrl = '/games/dos/{dos_path}';
            const dos = window.Dos(container, {{
                url: gameUrl
            }});
        }})();
    </script>
</body>
</html>"""

    def get_flash_browser_page(self, current_path):
        base_dir = os.path.join('games/flash', current_path)
        if not os.path.exists(base_dir):
            return f"<h2>Папка не найдена: {current_path}</h2>"

        items = os.listdir(base_dir)
        folders = []
        swf_files = []
        for item in items:
            full_item = os.path.join(base_dir, item)
            if os.path.isdir(full_item):
                folders.append(item)
            elif item.lower().endswith('.swf'):
                swf_files.append(item)

        folders.sort(key=lambda s: s.lower())
        swf_files.sort(key=lambda s: s.lower())

        html = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <title>Flash-игры</title>
    <style>
        body { background: #0a0a0a; font-family: 'Segoe UI', Arial, sans-serif; color: #ddd; padding: 12px; margin: 0; }
        .header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; margin-bottom: 20px; }
        .header h2 { color: #fff; font-size: 24px; margin: 0; }
        .back-btn { background: #333; border: none; color: #fff; padding: 8px 18px; border-radius: 20px; cursor: pointer; font-size: 14px; transition: background 0.2s; text-decoration: none; }
        .back-btn:hover { background: #555; }
        .controls { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 24px; align-items: center; }
        .search-input { flex: 1; min-width: 180px; padding: 10px 16px; border-radius: 30px; border: 1px solid #444; background: #1a1a1a; color: #fff; font-size: 16px; outline: none; }
        .search-input:focus { border-color: #888; }
        .upload-form { display: flex; gap: 8px; flex-wrap: wrap; }
        .upload-form input[type="file"] { display: none; }
        .upload-form label { background: #2a2a2a; padding: 8px 16px; border-radius: 30px; cursor: pointer; border: 1px solid #444; transition: background 0.2s; }
        .upload-form label:hover { background: #3a3a3a; }
        .upload-form button { background: #3a6ea5; border: none; color: #fff; padding: 8px 20px; border-radius: 30px; cursor: pointer; font-size: 14px; transition: background 0.2s; }
        .upload-form button:hover { background: #4a8ec5; }
        .item-list { display: flex; flex-direction: column; gap: 8px; }
        .item { display: flex; align-items: center; background: #161616; border-radius: 10px; padding: 10px 16px; border: 1px solid #2a2a2a; transition: background 0.2s; }
        .item:hover { background: #222; }
        .item a { color: #fff; text-decoration: none; flex: 1; }
        .item .icon { font-weight: bold; margin-right: 12px; font-size: 18px; }
        .folder .icon { color: #ff0; }
        .file .icon { color: #0f0; }
        .empty { color: #666; text-align: center; padding: 40px; font-size: 18px; }
        .back-link { margin-right: 12px; }
        @media (max-width: 600px) { .item { flex-wrap: wrap; } }
    </style>
</head>
<body>
    <div class="header">
        <h2>📁 Flash-игры</h2>
        <a href="index.html" class="back-btn">← Назад</a>
    </div>
    <div class="controls">
        <input type="text" class="search-input" id="searchInput" placeholder="🔍 Поиск..." oninput="filterItems()">
        <div class="upload-form">
            <form action="/upload_flash" method="post" enctype="multipart/form-data">
                <label for="fileInput">📤 Выбрать .swf</label>
                <input type="file" id="fileInput" name="file" accept=".swf" required>
                <button type="submit">Загрузить</button>
            </form>
        </div>
    </div>
    <div class="item-list" id="itemList">
"""
        if current_path:
            parent = os.path.dirname(current_path)
            if parent == "":
                parent_url = "/flash.html"
            else:
                parent_url = f"/flash.html?path={urllib.parse.quote(parent)}"
            html += f'<div class="item back-link"><span class="icon">⬆</span><a href="{parent_url}">На уровень выше</a></div>'

        if folders:
            for folder in folders:
                encoded = urllib.parse.quote(os.path.join(current_path, folder))
                html += f'<div class="item folder"><span class="icon">📁</span><a href="/flash.html?path={encoded}">{folder}</a></div>'

        if swf_files:
            for swf in swf_files:
                full_rel = os.path.join(current_path, swf).replace("\\", "/")
                encoded = urllib.parse.quote(full_rel)
                html += f'<div class="item file"><span class="icon">🎮</span><a href="/play_flash?file={encoded}">{swf}</a></div>'

        if not folders and not swf_files and not current_path:
            html += '<div class="empty">Нет игр. Загрузите .swf файлы через форму выше.</div>'
        elif not folders and not swf_files:
            html += '<div class="empty">В этой папке нет игр или подпапок.</div>'

        html += """
    </div>
    <script>
        function filterItems() {
            const query = document.getElementById('searchInput').value.toLowerCase();
            const items = document.querySelectorAll('.item');
            items.forEach(item => {
                const text = item.textContent.toLowerCase();
                item.style.display = text.includes(query) ? '' : 'none';
            });
        }
        document.addEventListener('DOMContentLoaded', function() {
            document.getElementById('searchInput').focus();
        });
    </script>
</body>
</html>"""
        return html

    def get_flash_player(self, swf_path):
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
    <title>Flash-игра</title>
    <style>
        body {{ margin: 0; background: #000; display: flex; justify-content: center; align-items: center; height: 100vh; overflow: hidden; flex-direction: column; }}
        object {{ max-width: 100%; max-height: 90vh; }}
        .back {{ margin-top: 10px; }}
        .back a {{ color: #888; text-decoration: none; font-size: 14px; background: #222; padding: 6px 16px; border-radius: 20px; }}
        .back a:hover {{ background: #333; }}
    </style>
</head>
<body>
    <object type="application/x-shockwave-flash" data="/games/flash/{swf_path}" width="800" height="600">
        <param name="movie" value="/games/flash/{swf_path}">
        <param name="allowFullScreen" value="true">
        <param name="wmode" value="opaque">
        <p style="color:white; text-align:center;">Flash Player не установлен или отключён.<br>На Android установите Flash Player APK и используйте Dolphin / Puffin.</p>
    </object>
    <div class="back"><a href="/flash.html">← Назад к списку</a></div>
</body>
</html>"""

    def log_message(self, format, *args):
        pass

if __name__ == '__main__':
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    for folder in ['games/nes', 'games/dos', 'games/flash', 'resources/WebNES', 'resources/js-dos']:
        os.makedirs(folder, exist_ok=True)

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), RetroServer) as httpd:
        import socket
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
        print(f"Сервер запущен на http://localhost:{PORT}")
        print(f"Для телефона: http://{local_ip}:{PORT}")
        print("Логин: admin  Пароль: 1234")
        print("Нажми Ctrl+C для остановки")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nСервер остановлен")
