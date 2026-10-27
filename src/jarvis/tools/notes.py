from collections.abc import Generator
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import sqlite3
import unicodedata

from jarvis.config import NOTES_DB_PATH


MAX_NOTE_LENGTH = 1000
MAX_QUERY_LENGTH = 200
RESULT_LIMIT = 5


def validate_text(value: object, label: str, max_length: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} doit être un texte non vide.")
    text = value.strip()
    if len(text) > max_length:
        raise ValueError(f"{label} ne doit pas dépasser {max_length} caractères.")
    return text


def _search_key(text: str) -> str:
    return "".join(
        character for character in unicodedata.normalize("NFD", text.casefold())
        if not unicodedata.combining(character)
    )


@contextmanager
def _connect() -> Generator[sqlite3.Connection]:
    NOTES_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(NOTES_DB_PATH, timeout=5)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.create_function("search_key", 1, _search_key, deterministic=True)
        connection.execute(
            "CREATE TABLE IF NOT EXISTS notes ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "content TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        yield connection


def _format_notes(rows: list[sqlite3.Row]) -> str:
    lines = []
    for row in rows:
        date = datetime.fromisoformat(row["created_at"]).astimezone()
        lines.append(
            f"Note {row['id']}, du {date:%d/%m/%Y à %H:%M} : {row['content']}"
        )
    return "\n".join(lines)


def add_note(content: str) -> str:
    """
    Enregistre une note locale uniquement sur demande explicite de l'utilisateur.

    Ne mémorise jamais automatiquement une conversation.

    Args:
        content: Texte à noter, fidèle à la demande, de 1 à 1000 caractères.
    """
    text = validate_text(content, "Le contenu de la note", MAX_NOTE_LENGTH)
    with _connect() as connection:
        cursor = connection.execute(
            "INSERT INTO notes (content, created_at) VALUES (?, ?)",
            (text, datetime.now(timezone.utc).isoformat()),
        )
        note_id = cursor.lastrowid
    return f"Note {note_id} enregistrée : {text}"


def get_recent_notes() -> str:
    """Lit les cinq dernières notes locales, de la plus récente à la plus ancienne."""
    with _connect() as connection:
        rows = connection.execute(
            "SELECT id, content, created_at FROM notes ORDER BY id DESC LIMIT ?",
            (RESULT_LIMIT,),
        ).fetchall()
    if not rows:
        return "Vous n'avez aucune note enregistrée."
    return "Voici vos dernières notes, cinq au maximum :\n" + _format_notes(rows)


def search_notes(query: str) -> str:
    """
    Recherche un texte dans les notes locales, sans distinction de casse ou d'accents.

    Renvoie au maximum cinq notes, de la plus récente à la plus ancienne.

    Args:
        query: Texte à rechercher dans les notes, de 1 à 200 caractères.
    """
    text = validate_text(query, "La recherche", MAX_QUERY_LENGTH)
    with _connect() as connection:
        rows = connection.execute(
            "SELECT id, content, created_at FROM notes "
            "WHERE instr(search_key(content), ?) > 0 ORDER BY id DESC LIMIT ?",
            (_search_key(text), RESULT_LIMIT),
        ).fetchall()
    if not rows:
        return "Aucune note ne correspond à cette recherche."
    return "Voici les notes trouvées, cinq au maximum :\n" + _format_notes(rows)
