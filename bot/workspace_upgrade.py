"""Compatibility layer for the improved learning workspace; no membership bypasses."""
import asyncio
import hashlib
import json
from html.parser import HTMLParser

from aiohttp import web

ADMIN_PAGES = {'/admin/', '/public-learning', '/learning'}
ADMIN_ACTIONS = {'/admin/action', '/public-learning/action', '/learning/action', '/learning/material/action'}
EDITORS = {
    'material_save': ('material', 'mini_app_materials', 'id'),
    'course_save': ('course', 'mini_app_courses', 'course_id'),
    'course_lesson_save': ('lesson', 'mini_app_course_units', 'lesson_id'),
    'course_block_save': ('block', 'mini_app_course_blocks', 'block_id'),
    'course_module_save': ('module', 'mini_app_course_modules', 'module_id'),
}


def edit_key(form):
    action = str(form.get('action') or '')
    if action not in EDITORS:
        return None
    kind, table, field = EDITORS[action]
    value = str(form.get(field) or '')
    return (f'{kind}:{int(value)}', table, int(value)) if value.isdigit() and int(value) > 0 else None


def fingerprint(row):
    return hashlib.sha256(json.dumps(dict(row), ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


async def versions(db):
    result = {}
    async with db.connect() as conn:
        for kind, table, _ in EDITORS.values():
            for row in await (await conn.execute(f'SELECT * FROM {table}')).fetchall():
                result[f'{kind}:{row["id"]}'] = fingerprint(row)
    return result


class FormVersions(HTMLParser):
    """Find edit forms so their rendered (not subsequently changed) version is kept."""
    def __init__(self):
        super().__init__()
        self.current = None
        self.keys = set()

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == 'form':
            self.current = {}
        elif tag == 'input' and self.current is not None and data.get('name'):
            self.current[data['name']] = data.get('value', '')

    def handle_endtag(self, tag):
        if tag == 'form' and self.current is not None:
            key = edit_key(self.current)
            if key:
                self.keys.add(key[0])
            self.current = None


def install(app, db, origin=None):
    locks = {}

    @web.middleware
    async def workspace(request, handler):
        admin_page = request.method == 'GET' and request.path in ADMIN_PAGES
        before = await versions(db) if admin_page else {}
        key = None
        if request.method == 'POST' and request.path in ADMIN_ACTIONS:
            scheme = request.headers.get('X-Forwarded-Proto', request.scheme)
            request_origin = f'{scheme}://{request.host}' if scheme in {'http', 'https'} else ''
            if origin and request.headers.get('Origin') not in {origin(), request_origin}:
                return web.json_response({'ok': False, 'message': 'Откройте админку на сайте клуба и повторите действие.'}, status=403)
            form = await request.post()
            key = edit_key(form)
        if key:
            name, table, item_id = key
            lock = locks.setdefault(name, asyncio.Lock())
            async with lock:
                async with db.connect() as conn:
                    row = await (await conn.execute(f'SELECT * FROM {table} WHERE id=?', (item_id,))).fetchone()
                supplied = str(form.get('__edit_version') or '')
                if row is None or supplied != fingerprint(row):
                    return web.json_response({'ok': False, 'conflict': True, 'message': 'Содержимое уже изменено в другой вкладке. Скачайте свой черновик и перечитайте страницу.'}, status=409)
                try:
                    response = await handler(request)
                except web.HTTPException as exc:
                    response = exc
                if isinstance(response, web.Response) and response.status == 200 and response.content_type == 'application/json':
                    async with db.connect() as conn:
                        row = await (await conn.execute(f'SELECT * FROM {table} WHERE id=?', (item_id,))).fetchone()
                    payload = json.loads(response.text)
                    if isinstance(payload, dict) and row is not None:
                        payload['_edit_key'], payload['_edit_version'] = name, fingerprint(row)
                        response.text = json.dumps(payload, ensure_ascii=False)
        else:
            response = await handler(request)
        if not isinstance(response, web.Response) or response.status != 200 or response.content_type != 'text/html':
            return response
        html = response.text or ''
        if admin_page and '<main' in html:
            html = html.replace('admin_autosave.js?v=2', 'admin_autosave.js?v=20261019-1')
            parser = FormVersions(); parser.feed(html)
            config = json.dumps({k: v for k, v in before.items() if k in parser.keys}, ensure_ascii=False).replace('<', '\\u003c')
            tags = '<link rel="stylesheet" href="/mini-app/static/admin_workspace.css?v=1">'
            html = html.replace('</head>', tags + '</head>')
            html = html.replace('</body>', '<script>window.NASTAUNIK_EDIT_VERSIONS=' + config + ';</script><script defer src="/mini-app/static/admin_workspace.js?v=1"></script></body>')
        elif '<div id="app">' in html and (request.path in {'/mini-app/', '/mini-app/preview'} or 'NASTAUNIK_SITE=true' in html):
            html = html.replace('</head>', '<link rel="stylesheet" href="/mini-app/static/learning_workspace.css?v=2"></head>')
            html = html.replace('</body>', '<script defer src="/mini-app/static/learning_workspace.js?v=1"></script></body>')
        response.text = html
        response.headers.pop('Content-Length', None)
        return response

    app.middlewares.append(workspace)
