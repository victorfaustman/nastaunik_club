import asyncio
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlencode

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from bot.database import Database
from bot.learning_admin_v2 import LearningAdmin
from bot.workspace_upgrade import install, versions


class WorkspaceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / 'test.db')
        await self.db.init()
        async with self.db.connect() as conn:
            await conn.execute("INSERT INTO mini_app_materials(id,title,full_description,status,created_at,updated_at) VALUES(1,'Initial','<p>Text</p>','published','now','now')")
            await conn.execute("INSERT INTO mini_app_courses(id,title,status,created_at,updated_at) VALUES(1,'Course','published','now','now')")
            await conn.execute("INSERT INTO mini_app_course_units(id,course_id,title,created_at,updated_at) VALUES(1,1,'Lesson','now','now')")
            await conn.commit()
        self.admin = LearningAdmin(self.db.path, lambda path, **query: ('/admin/action' if path.endswith('/action') else '/admin/') + '?' + urlencode(query))
        self.admin.media_dir = Path(self.tmp.name) / 'media'; self.admin.media_dir.mkdir()
        self.origin = ''
        app = web.Application(); install(app, self.db, lambda: self.origin)
        app.router.add_get('/admin/', self.admin.page)
        app.router.add_post('/admin/action', self.admin.action)
        async def public(request):
            return web.Response(text='<html><head></head><body><script>window.NASTAUNIK_SITE=true;</script><div id="app"></div></body></html>', content_type='text/html')
        app.router.add_get('/site/', public)
        self.client = TestClient(TestServer(app)); await self.client.start_server()
        self.origin = str(self.client.make_url('/')).rstrip('/')
        self.client.session.headers['Origin'] = self.origin

    async def asyncTearDown(self):
        await self.client.close(); self.tmp.cleanup()

    async def save(self, token, title='Saved'):
        return await self.client.post('/admin/action', data={'action':'material_save','id':'1','title':title,'full_description':'<p>Text</p>','autosave':'1','ajax':'1','__edit_version':token})

    async def test_real_forms_injected_with_initial_version(self):
        response = await self.client.get('/admin/?material=1')
        text = await response.text()
        self.assertEqual(response.status, 200)
        self.assertIn('admin_workspace.js?v=1', text)
        self.assertIn('admin_autosave.js?v=20261019-1', text)
        match = re.search(r'window.NASTAUNIK_EDIT_VERSIONS=(.*?);</script>', text)
        self.assertEqual(json.loads(match[1]), {'material:1': (await versions(self.db))['material:1']})
        public = await self.client.get('/site/')
        public_html = await public.text()
        self.assertIn('learning_workspace.js?v=1', public_html)
        self.assertIn('learning_workspace.css?v=2', public_html)

    async def test_stale_missing_and_serial_saves(self):
        initial = (await versions(self.db))['material:1']
        first = await self.save(initial)
        self.assertEqual(first.status, 200, await first.text())
        result = await first.json()
        self.assertNotEqual(initial, result['_edit_version'])
        stale = await self.save(initial, 'Stale overwrite')
        self.assertEqual(stale.status, 409)
        self.assertTrue((await stale.json())['conflict'])
        self.assertEqual((await self.save('')).status, 409)
        self.assertEqual((await self.save(result['_edit_version'], 'Second')).status, 200)
        async with self.db.connect() as conn:
            row = await (await conn.execute('SELECT title FROM mini_app_materials WHERE id=1')).fetchone()
        self.assertEqual(row['title'], 'Second')

    async def test_simultaneous_tabs_cannot_both_win(self):
        initial = (await versions(self.db))['material:1']
        responses = await asyncio.gather(self.save(initial, 'One'), self.save(initial, 'Two'))
        self.assertEqual(sorted(r.status for r in responses), [200,409])

    async def test_admin_mutations_reject_cross_origin(self):
        response = await self.client.post('/admin/action',data={'action':'material_save','id':'1'},headers={'Origin':'https://evil.example'})
        self.assertEqual(response.status,403)

    async def test_cleanup_protects_course_and_history_media(self):
        for name in ('content-course.mp4','content-revision.png','content-orphan.png'):
            path = self.admin.media_dir / name; path.write_bytes(b'fixture')
            os.utime(path, (1000000,1000000))
        async with self.db.connect() as conn:
            await conn.execute("INSERT INTO mini_app_course_blocks(lesson_id,block_type,content,created_at,updated_at) VALUES(1,'video','/mini-app/media/content-course.mp4','now','now')")
            await conn.execute("INSERT INTO mini_app_admin_revisions(entity_type,entity_id,snapshot_json,source,created_at) VALUES('material',1,?,'manual','now')", (json.dumps({'full_description':'<img src="/mini-app/media/content-revision.png">'}),))
            await conn.commit()
        self.assertEqual(await self.admin.cleanup_orphan_uploads(), 1)
        self.assertTrue((self.admin.media_dir/'content-course.mp4').is_file())
        self.assertTrue((self.admin.media_dir/'content-revision.png').is_file())
        self.assertFalse((self.admin.media_dir/'content-orphan.png').exists())

    async def test_removed_cover_is_retained_and_restorable(self):
        cover = self.admin.media_dir / 'cover-history.png'; cover.write_bytes(b'fixture')
        async with self.db.connect() as conn:
            await conn.execute("UPDATE mini_app_materials SET cover_url='/mini-app/media/cover-history.png' WHERE id=1")
            snapshot = await self.admin.material_snapshot(conn,1)
            await self.admin.save_revision(conn,'material',1,snapshot,'manual')
            revision = (await (await conn.execute('SELECT MAX(id) FROM mini_app_admin_revisions')).fetchone())[0]
            await self.admin.remove_cover(conn,1)
            await conn.commit()
        self.assertTrue(cover.is_file())
        response = await self.client.post('/admin/action',data={'action':'material_revision_restore','id':'1','revision_id':str(revision)})
        self.assertEqual(response.status,200,await response.text())
        async with self.db.connect() as conn:
            row = await (await conn.execute('SELECT cover_url FROM mini_app_materials WHERE id=1')).fetchone()
        self.assertEqual(row['cover_url'],'/mini-app/media/cover-history.png')


if __name__ == '__main__':
    unittest.main()
