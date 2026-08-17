# Production mutation artifacts

Canonical production mutation artifacts use the `windows-safe-v1` layout:

- final: `GO/pm/<full-64-hex-mutation-id>/`
- transaction: `GO/pm/.tmp/<16-hex-random-token>/`

The physical path is audit metadata and is excluded from mutation IDs and frozen
scientific provenance. Final directories are immutable and are atomically renamed
from a transaction on the same volume. The configured conservative absolute-path
limit is 240 characters.
