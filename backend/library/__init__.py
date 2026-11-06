"""Built-in free score library (M6).

Public surface used by the API layer and the ingest scripts:

* :mod:`backend.library.db`       — SQLite schema, storage guard, stats
* :mod:`backend.library.search`   — FTS5 search / detail / pagination
* :mod:`backend.library.external` — B-tier links + "search on origin" cards
* :mod:`backend.library.ingest`   — shared PDMX/Mutopia/OpenHymnal helpers
* :mod:`backend.library.convert`  — A-tier piece -> harmonica tab payload
"""
from .convert import build_payload, convert_piece, options_from_dict
from .db import (SCHEMA_VERSION, StorageLimitError, connect, default_db_path,
                 ensure_capacity, get_meta, init_db, library_mode, max_bytes,
                 storage_stats)
from .external import (SEARCH_CARDS, get_external, search_cards,
                       search_external, upsert_external)
from .models import PROVIDERS, SCHEMA, piece_to_dict, provider_info, providers
from .search import get_files, get_midi, get_piece, popular
from .search import search as search_pieces

__all__ = [
    "SCHEMA", "SCHEMA_VERSION", "StorageLimitError", "PROVIDERS", "SEARCH_CARDS",
    "build_payload", "connect", "convert_piece", "default_db_path",
    "ensure_capacity", "get_external", "get_files", "get_meta", "get_midi",
    "get_piece", "init_db", "library_mode", "max_bytes", "options_from_dict",
    "piece_to_dict", "popular", "provider_info", "providers", "search_pieces",
    "search_cards", "search_external", "storage_stats", "upsert_external",
]
