# Invitation to the new AI-agents video

User authorized this one-off announcement on 18 December 2026 to bot users who
are not currently members of the Telegram club. No ongoing campaign was enabled.

Message:

> Бесплатный доступ до 1 февраля!
>
> Сегодня в клубе новое видео про ИИ-агентов!
>
> Проходите по ссылке и изучайте 👇

Button: «Войти в клуб и посмотреть».

Audience selection checks live Telegram membership rather than the paid-status
column, because winter access is currently active for everyone. Administrators
and existing campaign exclusions are preserved. Members and indeterminate or
restricted accounts are not sent an invitation. Membership is checked again
immediately before delivery. No bans are lifted.

Each intended recipient receives a newly generated, single-use Telegram club
invitation, expiring at 00:00 Minsk on 1 February 2027. Links and Telegram message
IDs are stored only in a private server-side ledger, not in Git or this report.

The standalone script does not change application code or subscription dates,
restart services, read bot updates, or install a recurring task. Telegram's
accepted sends are recorded; acceptance is not evidence that a person read the
message. Re-running the same campaign skips recorded sends and ambiguous network
outcomes rather than risking duplicate delivery. The text's «Сегодня» is guarded
by a same-day execution check.

Audit: `/opt/nastaunik-broadcasts/ai-agents-2026-12-18.sqlite3` (private).
The broadcast summary and successful deliveries are also recorded in the existing
CRM broadcast/action logs. A SQLite backup precedes these log writes.

Nine isolated tests passed on the server with mocked Telegram calls and a
temporary SQLite database, including membership filtering, fresh-link expiry,
foreign access without an expiry date, and blocked/uncertain delivery handling.

## Verified result

- 128 bot-database accounts checked.
- 33 existing club members skipped; 1 existing administrator exclusion preserved.
- 5 accounts remained indeterminate (`PARTICIPANT_ID_INVALID`) after rechecking;
  they were not included in the dispatch.
- 89 confirmed nonmembers targeted: Telegram accepted 55 messages and refused
  34 because the private bot chat was blocked/unavailable.
- Each of the 55 accepted sends has a message ID and distinct fresh invite link.
  No queued, ambiguous, or in-flight sends remain. The CRM summary is 89/55/34,
  with 55 corresponding action-log entries.
- Backup: `/opt/nastaunik-backups/agents-broadcast-20261218-151315`.
- Both the bot and web service remained active; neither service was restarted.
