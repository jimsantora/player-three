"""Numbered schema migrations, applied in order by `player-three migrate`.

Files are named `NNNN_short_name.sql` (e.g. `0001_users.sql`). Each runs once, in its own
transaction, and is recorded in `schema_version`. Never edit a file once it has been applied
anywhere; add a new one.
"""
