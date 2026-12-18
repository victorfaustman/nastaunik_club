import sqlite3
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage
from scripts.send_agents_invitation import disposition, send_one, END


class InvitationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'source.db'
        with sqlite3.connect(self.path) as db:
            db.executescript('''
                CREATE TABLE winter_campaign(id TEXT,enabled INTEGER,excluded_json TEXT);
                INSERT INTO winter_campaign VALUES('winter-2026-2027',1,'[]');
                CREATE TABLE users(telegram_id INTEGER,current_status TEXT,access_end_at TEXT,is_lifetime_free INTEGER);
                INSERT INTO users VALUES(42,'active','2099-01-31T21:00:00',0);
            ''')
        self.settings = SimpleNamespace(database_path=self.path, club_chat_id=-100123)
        self.ledger = sqlite3.connect(':memory:')
        self.ledger.executescript('''
            CREATE TABLE deliveries(telegram_id INTEGER PRIMARY KEY,state TEXT,updated_at TEXT,
                invite_link TEXT,message_id INTEGER,error TEXT);
            INSERT INTO deliveries(telegram_id,state) VALUES(42,'eligible');
        ''')
        self.bot = SimpleNamespace(
            get_chat_member=AsyncMock(return_value=SimpleNamespace(status='left')),
            create_chat_invite_link=AsyncMock(return_value=SimpleNamespace(
                invite_link='https://t.me/+test',is_revoked=False,member_limit=1,
                creates_join_request=False,expire_date=END)),
            send_message=AsyncMock(return_value=SimpleNamespace(message_id=7)),
        )

    def tearDown(self):
        self.ledger.close()
        self.tmp.cleanup()

    def state(self):
        return self.ledger.execute('SELECT state FROM deliveries').fetchone()[0]

    def test_only_confirmed_nonmembers_are_eligible(self):
        for status in ('member','administrator','creator'):
            self.assertEqual(disposition(SimpleNamespace(status=status)), 'already_member')
        self.assertEqual(disposition(SimpleNamespace(status='restricted',is_member=True)), 'already_member')
        self.assertEqual(disposition(SimpleNamespace(status='restricted',is_member=False)), 'restricted')
        self.assertEqual(disposition(SimpleNamespace(status='kicked')), 'restricted')
        self.assertEqual(disposition(SimpleNamespace(status='left')), 'eligible')
        self.assertEqual(disposition(SimpleNamespace(status='unknown')), 'check_failed')

    async def test_fresh_link_expires_at_campaign_end_and_send_is_recorded(self):
        await send_one(self.bot,self.settings,self.ledger,42)
        self.assertEqual(self.state(),'sent')
        self.assertEqual(self.ledger.execute('SELECT message_id FROM deliveries').fetchone()[0],7)
        kwargs = self.bot.create_chat_invite_link.await_args.kwargs
        self.assertEqual(kwargs['expire_date'],END)
        self.assertEqual(kwargs['member_limit'],1)
        self.assertFalse(kwargs['creates_join_request'])
        self.assertEqual(self.bot.send_message.await_args.kwargs['reply_markup'].inline_keyboard[0][0].url,'https://t.me/+test')
        self.assertEqual(END.isoformat(),'2027-02-01T00:00:00+03:00')

    async def test_newly_joined_member_is_skipped(self):
        self.bot.get_chat_member.return_value = SimpleNamespace(status='member')
        await send_one(self.bot,self.settings,self.ledger,42)
        self.assertEqual(self.state(),'already_member')
        self.bot.send_message.assert_not_awaited()
        self.bot.create_chat_invite_link.assert_not_awaited()

    async def test_failed_membership_check_never_sends(self):
        self.bot.get_chat_member.side_effect = TimeoutError()
        await send_one(self.bot,self.settings,self.ledger,42)
        self.assertEqual(self.state(),'check_failed')
        self.bot.send_message.assert_not_awaited()

    async def test_no_access_is_not_overridden(self):
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE users SET current_status='expired'")
        await send_one(self.bot,self.settings,self.ledger,42)
        self.assertEqual(self.state(),'no_access')
        self.bot.send_message.assert_not_awaited()

    async def test_active_foreign_access_without_end_date_is_valid(self):
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE users SET access_end_at=NULL')
        await send_one(self.bot,self.settings,self.ledger,42)
        self.assertEqual(self.state(),'sent')

    async def test_expired_date_is_not_overridden(self):
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE users SET access_end_at='2020-01-01T00:00:00'")
        await send_one(self.bot,self.settings,self.ledger,42)
        self.assertEqual(self.state(),'no_access')
        self.bot.send_message.assert_not_awaited()

    async def test_blocked_bot_is_not_retried(self):
        self.bot.send_message.side_effect = TelegramForbiddenError(SendMessage(chat_id=42,text='test'),'blocked')
        await send_one(self.bot,self.settings,self.ledger,42)
        self.assertEqual(self.state(),'blocked')
        self.assertEqual(self.bot.send_message.await_count,1)

    async def test_ambiguous_send_is_not_retried(self):
        self.bot.send_message.side_effect = TimeoutError()
        await send_one(self.bot,self.settings,self.ledger,42)
        self.assertEqual(self.state(),'uncertain')
        self.assertEqual(self.bot.send_message.await_count,1)


if __name__ == '__main__':
    unittest.main()
