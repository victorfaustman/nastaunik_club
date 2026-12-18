"""One-off, resumable invitation authorized on 18 December 2026.

Prepare checks actual Telegram membership, not subscription status (everyone has
winter access). Send checks membership again. Ambiguous sends are never retried.
No polling, membership grants, unbans, service restarts, or scheduled tasks.
"""
import argparse
import asyncio
from collections import Counter
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from dotenv import load_dotenv

CAMPAIGN = 'ai-agents-2026-12-18'
TZ = ZoneInfo('Europe/Minsk')
END = datetime(2027, 2, 1, tzinfo=TZ)
TEXT = ('Бесплатный доступ до 1 февраля!\n\n'
        'Сегодня в клубе новое видео про ИИ-агентов!\n\n'
        'Проходите по ссылке и изучайте 👇')
BUTTON = 'Войти в клуб и посмотреть'
ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / 'bot/config.py').exists():
    ROOT = Path('/opt/club-bot')
sys.path.insert(0, str(ROOT))


def stamp():
    return datetime.now(TZ).isoformat(timespec='seconds')


def disposition(member):
    status = str(member.status)
    if status in {'member', 'administrator', 'creator'} or (
            status == 'restricted' and getattr(member, 'is_member', False)):
        return 'already_member'
    if status == 'left':
        return 'eligible'
    # Never lift an intentional ban/restriction merely to send an invitation.
    return 'restricted' if status in {'kicked', 'restricted'} else 'check_failed'


async def limited(operation):
    for attempt in range(3):
        try:
            return await operation()
        except TelegramRetryAfter as exc:
            if attempt == 2 or exc.retry_after > 60:
                raise
            await asyncio.sleep(exc.retry_after + 1)


def update(ledger, uid, state, **values):
    values.update(state=state, updated_at=stamp())
    names = list(values)
    ledger.execute('UPDATE deliveries SET ' + ','.join(n + '=?' for n in names) + ' WHERE telegram_id=?',
                   [values[n] for n in names] + [uid])
    ledger.commit()


def counts(ledger):
    return dict(ledger.execute('SELECT state,COUNT(*) FROM deliveries GROUP BY state').fetchall())


async def prepare(bot, settings, ledger):
    if ledger.execute('SELECT COUNT(*) FROM deliveries').fetchone()[0]:
        print(json.dumps({'existing_snapshot': counts(ledger)}, ensure_ascii=False), flush=True)
        return
    with sqlite3.connect(f'file:{settings.database_path}?mode=ro', uri=True) as db:
        cfg = db.execute('SELECT enabled,excluded_json FROM winter_campaign WHERE id=?', ('winter-2026-2027',)).fetchone()
        assert cfg and cfg[0], 'Winter access is not enabled'
        excluded = set(json.loads(cfg[1])) | settings.admin_ids
        ids = [r[0] for r in db.execute('SELECT telegram_id FROM users WHERE telegram_id>0 ORDER BY telegram_id')]
    for index, uid in enumerate(ids, 1):
        if uid in excluded:
            state = 'excluded'
        else:
            try:
                member = await limited(lambda: bot.get_chat_member(settings.club_chat_id, uid))
                state = disposition(member)
            except Exception as exc:
                if isinstance(exc, TelegramRetryAfter):
                    raise
                state = 'check_failed'
        ledger.execute('INSERT INTO deliveries(telegram_id,state,updated_at) VALUES (?,?,?)', (uid, state, stamp()))
        ledger.commit()
        await asyncio.sleep(.10)
        if index % 25 == 0:
            print(json.dumps({'checked': index, 'states': counts(ledger)}), flush=True)
    ledger.execute("INSERT INTO metadata(key,value) VALUES ('prepared','1')")
    ledger.commit()
    print(json.dumps({'prepared': True, 'states': counts(ledger)}, ensure_ascii=False), flush=True)


async def send_one(bot, settings, ledger, uid):
    try:
        member = await limited(lambda: bot.get_chat_member(settings.club_chat_id, uid))
    except Exception:
        update(ledger, uid, 'check_failed')
        return
    state = disposition(member)
    if state != 'eligible':
        update(ledger, uid, state)
        return
    # Use the current real entitlement without calling Database.get_user, which
    # can enroll users. The campaign is already enabled and provisioned.
    with sqlite3.connect(f'file:{settings.database_path}?mode=ro', uri=True) as db:
        cfg = db.execute('SELECT enabled,excluded_json FROM winter_campaign WHERE id=?', ('winter-2026-2027',)).fetchone()
        user = db.execute('SELECT current_status,access_end_at,is_lifetime_free FROM users WHERE telegram_id=?', (uid,)).fetchone()
    if not cfg or not cfg[0] or uid in json.loads(cfg[1]) or not user:
        update(ledger, uid, 'excluded')
        return
    end = datetime.fromisoformat(user[1]) if user[1] else None
    if end is not None and end.tzinfo is None:
        end = end.replace(tzinfo=ZoneInfo('UTC'))
    if user[0] not in {'active', 'grace_period', 'trial_active'} or (end is not None and not user[2] and end < datetime.now(TZ)):
        update(ledger, uid, 'no_access')
        return
    row = ledger.execute('SELECT invite_link FROM deliveries WHERE telegram_id=?', (uid,)).fetchone()
    link = row[0]
    if not link:
        update(ledger, uid, 'creating_link')
        try:
            invite = await limited(lambda: bot.create_chat_invite_link(
                settings.club_chat_id, name=f'Agents1812 {uid}',
                expire_date=END, member_limit=1, creates_join_request=False))
            assert not invite.is_revoked and invite.member_limit == 1 and not invite.creates_join_request
            assert invite.expire_date and int(invite.expire_date.timestamp()) == int(END.timestamp())
            link = invite.invite_link
            assert link.startswith('https://t.me/+')
            update(ledger, uid, 'eligible', invite_link=link)
        except Exception as exc:
            update(ledger, uid, 'link_failed', error=type(exc).__name__)
            return
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=BUTTON, url=link)]])
    update(ledger, uid, 'sending')
    try:
        message = await limited(lambda: bot.send_message(
            uid, TEXT, reply_markup=keyboard, parse_mode=None, disable_web_page_preview=True))
    except TelegramForbiddenError:
        update(ledger, uid, 'blocked', error='Telegram refused delivery')
    except TelegramBadRequest:
        update(ledger, uid, 'failed', error='Telegram rejected the message')
    except TelegramRetryAfter:
        update(ledger, uid, 'eligible', error='Rate limited; not delivered')
        raise
    except Exception as exc:
        # A timeout can mean Telegram accepted a send. Do not retry blindly.
        update(ledger, uid, 'uncertain', error=type(exc).__name__)
    else:
        update(ledger, uid, 'sent', message_id=message.message_id, error=None)


def log_result(settings, ledger):
    states = Counter(counts(ledger))
    recipients = sum(states[s] for s in ('sent', 'blocked', 'failed', 'uncertain', 'eligible', 'creating_link', 'link_failed', 'no_access'))
    with sqlite3.connect(settings.database_path) as db:
        db.execute('BEGIN IMMEDIATE')
        audience = 'bot_nonmembers:' + CAMPAIGN
        existing = db.execute('SELECT id FROM broadcast_logs WHERE audience=? ORDER BY id LIMIT 1', (audience,)).fetchone()
        failures = sum(states[s] for s in ('blocked', 'failed', 'uncertain', 'link_failed'))
        if existing:
            db.execute('UPDATE broadcast_logs SET recipients_count=?,sent_count=?,failed_count=? WHERE id=?',
                       (recipients, states['sent'], failures, existing[0]))
        else:
            db.execute('INSERT INTO broadcast_logs(audience,message,recipients_count,sent_count,failed_count,created_at) VALUES (?,?,?,?,?,?)',
                       (audience, TEXT, recipients, states['sent'], failures, datetime.utcnow().isoformat(timespec='seconds')))
        for uid, message_id in ledger.execute("SELECT telegram_id,message_id FROM deliveries WHERE state='sent'"):
            exists = db.execute('SELECT 1 FROM action_logs WHERE telegram_id=? AND action_type=? AND details=?',
                                (uid, 'broadcast_received', CAMPAIGN)).fetchone()
            if not exists:
                db.execute('INSERT INTO action_logs(telegram_id,action_type,title,details,created_at) VALUES (?,?,?,?,?)',
                           (uid, 'broadcast_received', 'Приглашение: новое видео про ИИ-агентов', CAMPAIGN, datetime.utcnow().isoformat(timespec='seconds')))
        db.commit()


async def main():
    import fcntl
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--send', action='store_true')
    args = parser.parse_args()
    assert datetime.now(TZ).date().isoformat() == '2026-12-18', 'The word today requires a same-day campaign'
    load_dotenv(ROOT / '.env')
    from bot.config import load_settings
    settings = load_settings()
    assert settings.club_chat_id, 'Club chat is not configured'
    directory = Path('/opt/nastaunik-broadcasts')
    directory.mkdir(mode=0o700, exist_ok=True)
    os.umask(0o077)
    with (directory / (CAMPAIGN + '.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with sqlite3.connect(directory / (CAMPAIGN + '.sqlite3')) as ledger:
            ledger.executescript('''
                CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS deliveries(
                    telegram_id INTEGER PRIMARY KEY,state TEXT NOT NULL,invite_link TEXT,
                    message_id INTEGER,error TEXT,updated_at TEXT NOT NULL);
            ''')
            fingerprint = hashlib.sha256((TEXT + BUTTON).encode()).hexdigest()
            ledger.execute("INSERT OR IGNORE INTO metadata(key,value) VALUES ('content',?)", (fingerprint,))
            assert ledger.execute("SELECT value FROM metadata WHERE key='content'").fetchone()[0] == fingerprint
            ledger.commit()
            async with Bot(settings.bot_token) as bot:
                me = await bot.get_me()
                assert me.username == 'nastaunik_club_bot', 'Wrong bot'
                bot_member = await bot.get_chat_member(settings.club_chat_id, me.id)
                assert str(bot_member.status) == 'administrator' and bot_member.can_invite_users
                if not args.send:
                    await prepare(bot, settings, ledger)
                    return
                assert ledger.execute("SELECT 1 FROM metadata WHERE key='prepared'").fetchone(), 'Prepare the audience first'
                if not ledger.execute("SELECT 1 FROM metadata WHERE key='backup'").fetchone():
                    backup = Path('/opt/nastaunik-backups') / ('agents-broadcast-' + datetime.now(TZ).strftime('%Y%m%d-%H%M%S'))
                    backup.mkdir(mode=0o700)
                    with sqlite3.connect(f'file:{settings.database_path}?mode=ro', uri=True) as source, sqlite3.connect(backup / 'bot.db') as target:
                        source.backup(target)
                    os.chmod(backup / 'bot.db', 0o600)
                    ledger.execute("INSERT INTO metadata(key,value) VALUES ('backup',?)", (str(backup),))
                    ledger.commit()
                # Do not silently resume an uncertain external delivery.
                ledger.execute("UPDATE deliveries SET state='uncertain' WHERE state='sending'")
                ledger.commit()
                ids = [r[0] for r in ledger.execute("SELECT telegram_id FROM deliveries WHERE state IN ('eligible','no_access') ORDER BY telegram_id")]
                for index, uid in enumerate(ids, 1):
                    try:
                        await send_one(bot, settings, ledger, uid)
                    finally:
                        log_result(settings, ledger)
                    await asyncio.sleep(.25)
                    if index % 10 == 0:
                        print(json.dumps({'processed': index, 'states': counts(ledger)}), flush=True)
                print(json.dumps({'complete': True, 'states': counts(ledger)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    asyncio.run(main())
