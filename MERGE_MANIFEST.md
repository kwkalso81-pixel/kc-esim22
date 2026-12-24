# KC e-SIM Hi-Tech — merge manifest

## Active application
The runnable application is the root of this directory. The latest `kc-esim-hitech-final-build.zip` was selected as the runtime base because it contains the broadest single integrated handler/service implementation and the welcome artwork. The two earlier source archives were reviewed and their extracted source trees are retained under `legacy_sources/admins/` and `legacy_sources/roles/` for traceability. Exact original ZIP snapshots are retained under `legacy_sources/original_archives/`.

## Access policy
The active configuration authorizes exactly these two IDs as equal superadmins:
- `7782128805`
- `9193308942`

`ADMIN_ID` and `SELLER_ID` remain accepted as legacy deployment variables, but neither variable grants permissions to any other account. Do not add IDs to the allowlist without the owner's instruction.

## Fixed business constraints
- Operators accepted by the active ticket flow: ВТБ, Газпром, Альфа only.
- Client languages: Russian (default) and English.
- Brand handle: `@gdemol`.
- Up to five photos per ticket.

## Active feature map
See `handlers.py`, `services.py`, `models.py`, and `keyboards.py`. The app currently includes ticket creation/listing, operator selection, photo attachments, customer replies, admin queue/search, ticket status and priority, photo/text admin replies, history, internal notes, archive/restore, ticket merge, user cards, block/unblock, VIP flags, basic analytics, CSV export, audit/system logs, SQLite backup/restore, quick-reply creation, scheduled broadcasts and unanswered-ticket reminders.

## Preserved earlier work
The earlier admin and role implementations are kept in full as source snapshots. Their seller-specific access policy is intentionally not active; the current authorization boundary supersedes it and grants both owner-specified IDs equal superadmin rights.

## Verification performed in this build environment
- `python -m unittest discover -v`: 8 tests passed.
- `python -m compileall -q .`: passed.
- All three source ZIP snapshots passed ZIP integrity checks.

## Not represented as verified
No production Telegram token or FadeHost account was supplied. Live Telegram delivery, polling, hosting, provider database behavior and deployment restart behavior were not tested. The source's own README lists remaining requirements that are not fully implemented yet; this package must not be described as fully complete against every item in the original specification until those are implemented and integration-tested.
