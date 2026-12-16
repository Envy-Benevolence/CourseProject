# Libra Atlas World 6.0

## Installation
Stop the server, back up `library.db` (and `.jwt_secret` if present), then extract the update into the existing `elibrary` directory. Start `start.bat` and refresh with Ctrl+F5. Existing data and Silero installation stay in place. For a clean install use the existing installers in `downloads`. New tables are created automatically by SQLAlchemy.

## Changes
- Physical bookmarks show saved progress and count of notes; a gold ribbon identifies a completed progress record. Profile unlocks emerald and sapphire ribbon colors at levels 2 and 3. The cosmetic selection is stored in the browser.
- Opening from the wheel plays a cinematic cover-opening transition; simplified/reduced motion modes bypass it.
- The hero atmosphere uses browser-local time and northern-hemisphere seasons, with periodic refresh while visible. It is a decorative effect, not a weather forecast.
- Community: public profiles show approved published books, book comments are attached to a page, public clubs can be created/joined/left, direct messages are private to participants, reports receive moderation feedback. Messages refresh manually; no WebSocket or encryption-at-rest. A reported message is visible to admins only through its report snapshot.
- Profile: XP based on recorded progress, reviews and approved publications, plus ranks, achievements and day streaks. It is not proof that the user actually read a book. Daily tracking begins with this version.
- Admin: real database counts, charts, account blocking, role promotion, reports, reversible archival, ISBN/publisher/language/tags, probable duplicates (exact normalized title and author), Excel-compatible CSV, audit trail for catalog changes and moderation. Existing moderation and editing remain available. Admin accounts cannot be demoted/blocked through this UI. Archived books prevent deletion of their category until restored and moved. No destructive data migration.
- Public hosting: existing Cloudflare demo BAT included; social features are suitable for a local/demo project, not a hardened production service. Do not publicly expose the service without appropriate safeguards, moderation, upload protection, rate limits and backups.

## Testing
`python -m tests.community` checks access controls, comments, clubs, private messages, report handling, progress, metadata, archive restore, blocking and persistence. `python -m tests.smoke`, `python -m tests.moderation`, `python -m tests.world` cover previous core functions. In the build environment Passlib was replaced only during tests with a local bcrypt adapter, not included in the release. Chromium isolated interface tests bridged to the actual TestClient; direct browser navigation was blocked. Silero was not retested with its actual neural model. The original explanatory report describes the prior version and needs updating.
