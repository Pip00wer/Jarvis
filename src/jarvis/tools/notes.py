from collections.abc import Callable, Generator
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
import re
import sqlite3
import unicodedata

from jarvis.config import NOTES_DB_PATH


MAX_NOTE_LENGTH = 1000
MAX_QUERY_LENGTH = 200
MAX_OFFSET = 100000
RESULT_LIMIT = 5
NOTE_ACTIONS = {"add", "recent", "search", "delete"}
TASK_ACTIONS = {"add", "today", "list", "for_date", "complete", "completed", "delete"}
TODAY_EXPRESSIONS = (
    "aujourd'hui", "aujourdhui", "ce matin", "cet apres-midi", "cet apres midi",
    "cette apres-midi", "cette apres midi", "ce soir",
)
WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MONTHS = (
    "janvier", "fevrier", "mars", "avril", "mai", "juin",
    "juillet", "aout", "septembre", "octobre", "novembre", "decembre",
)
DAY_WORDS = (
    "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf",
    "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize",
    "dix sept", "dix huit", "dix neuf", "vingt", "vingt et un", "vingt deux",
    "vingt trois", "vingt quatre", "vingt cinq", "vingt six", "vingt sept",
    "vingt huit", "vingt neuf", "trente", "trente et un",
)
DAY_NUMBERS = {word: str(index) for index, word in enumerate(DAY_WORDS, start=1)}
DAY_NUMBERS.update({"premier": "1", "1er": "1"})
NAMED_DATE = re.compile(
    r"(?<!\w)(?:le\s+)?(?P<day>"
    + "|".join(re.escape(word).replace(r"\ ", r"[\s-]+")
               for word in sorted(DAY_NUMBERS, key=len, reverse=True))
    + r"|\d{1,2})\s+(?P<month>" + "|".join(MONTHS)
    + r")(?:\s+(?P<year>\d{4}))?(?!\w)"
)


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


def _date_key(value: str) -> str:
    text = " ".join(_search_key(value).replace("’", "'").split())

    def numeric_day(match: re.Match[str]) -> str:
        day = " ".join(match["day"].replace("-", " ").split())
        day = DAY_NUMBERS.get(day, day)
        return f"{int(day)} {match['month']}" + (
            f" {match['year']}" if match["year"] else ""
        )

    return NAMED_DATE.sub(numeric_day, text)


def contains_due_date(source: str, text: str) -> bool:
    source = _date_key(source)
    text = _date_key(text)
    expressions = TODAY_EXPRESSIONS if text in TODAY_EXPRESSIONS else (text,)
    prefix = r"(?<!apres )(?<!apres-)" if text == "demain" else ""
    suffix = r"(?!\s+prochain\b)" if text in WEEKDAYS else ""
    if NAMED_DATE.fullmatch(text) and not re.search(r"\d{4}$", text):
        suffix = r"(?!\s+\d{4}\b)"
    return any(
        re.search(prefix + r"(?<!\w)" + re.escape(expression) + r"(?!\w)" + suffix, source)
        is not None for expression in expressions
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
        connection.execute(
            "CREATE TABLE IF NOT EXISTS tasks ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL, "
            "due_date TEXT NOT NULL, created_at TEXT NOT NULL, completed_at TEXT)"
        )
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
        if "completed_at" not in columns:
            connection.execute("ALTER TABLE tasks ADD COLUMN completed_at TEXT")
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
    Enregistre une note locale sur demande explicite.

    Args:
        content: Texte exact (1 à 1000 car.).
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
    """Lit les 5 dernières notes locales."""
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
    Recherche un texte dans les notes (5 résultats max).

    Args:
        query: Mots recherchés (1 à 200 car.).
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


def local_today() -> date:
    return datetime.now().astimezone().date()


def resolve_due_date(value: str) -> date:
    text = _date_key(validate_text(value, "La date", 40))
    today = local_today()
    if text in TODAY_EXPRESSIONS:
        return today
    relative = {"aujourd'hui": 0, "aujourdhui": 0, "demain": 1,
                "apres-demain": 2, "apres demain": 2}
    if text in relative:
        return today + timedelta(days=relative[text])
    if text in WEEKDAYS:
        return today + timedelta(days=(WEEKDAYS.index(text) - today.weekday()) % 7)
    if text.endswith(" prochain") and text.removesuffix(" prochain") in WEEKDAYS:
        weekday = WEEKDAYS.index(text.removesuffix(" prochain"))
        return today + timedelta(days=7 - today.weekday() + weekday)
    named = NAMED_DATE.fullmatch(text)
    if named:
        day, month = int(named["day"]), MONTHS.index(named["month"]) + 1
        if named["year"]:
            return date(int(named["year"]), month, day)
        # L'année 2000 valide aussi le 29 février, sans accepter le 31 avril.
        date(2000, month, day)
        for year in range(today.year, min(today.year + 9, 10000)):
            try:
                candidate = date(year, month, day)
            except ValueError:
                continue  # Le 29 février attend la prochaine année bissextile.
            if candidate >= today:
                return candidate
        raise ValueError("Aucune prochaine occurrence représentable pour cette date.")
    for pattern in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            parsed = datetime.strptime(text, pattern).date()
        except ValueError:
            continue
        if parsed.strftime(pattern) == text:
            return parsed
    raise ValueError(
        "Date non reconnue. Précisez aujourd'hui, demain, après-demain, un jour "
        "de semaine, vendredi prochain, le 3 novembre (avec ou sans année), "
        "ou une date complète (JJ/MM/AAAA)."
    )


def add_task(content: str, due_date: str) -> str:
    """
    Ajoute une tâche datée sur demande explicite.

    Args:
        content: Texte exact de la tâche (1 à 1000 car.).
        due_date: Expression de date copiée telle quelle (ex. aujourd'hui, ce soir,
            demain, vendredi prochain, le 3 novembre, JJ/MM/AAAA).
    """
    text = validate_text(content, "Le contenu de la tâche", MAX_NOTE_LENGTH)
    due = resolve_due_date(due_date)
    with _connect() as connection:
        cursor = connection.execute(
            "INSERT INTO tasks (content, due_date, created_at) VALUES (?, ?, ?)",
            (text, due.isoformat(), datetime.now(timezone.utc).isoformat()),
        )
        task_id = cursor.lastrowid
    return f"Tâche {task_id} prévue le {due:%d/%m/%Y} : {text}"


def get_today_tasks() -> str:
    """Lit les tâches à faire aujourd'hui et en retard."""
    today = local_today().isoformat()
    sections = []
    with _connect() as connection:
        for label, operator in (("Aujourd'hui", "="), ("En retard", "<")):
            rows = connection.execute(
                f"SELECT id, content, due_date FROM tasks WHERE completed_at IS NULL AND due_date {operator} ? "
                "ORDER BY due_date, id LIMIT ?",
                (today, RESULT_LIMIT + 1),
            ).fetchall()
            lines = [
                f"Tâche {row['id']}, prévue le "
                f"{date.fromisoformat(row['due_date']):%d/%m/%Y} : {row['content']}"
                for row in rows[:RESULT_LIMIT]
            ]
            if len(rows) > RESULT_LIMIT:
                lines.append("D'autres tâches existent dans ce groupe ; consultez la liste des tâches.")
            sections.append(label + " :\n" + ("\n".join(lines) if lines else "Aucune tâche."))
    return "\n".join(sections)


def get_tasks(offset: int = 0) -> str:
    """
    Liste 5 tâches à faire (y compris futures) par date.

    Args:
        offset: Décalage de pagination (0, 5, 10…).
    """
    return _task_page(offset)


def get_tasks_for_date(due_date: str, offset: int = 0) -> str:
    """
    Consulte les tâches à faire d'un jour précis (sans retards).

    Args:
        due_date: Date copiée telle quelle (demain, lundi, vendredi prochain,
            le 3 novembre, JJ/MM/AAAA).
        offset: Décalage de pagination (0, 5, 10…).
    """
    due = resolve_due_date(due_date)
    return f"Tâches du {due:%d/%m/%Y} :\n" + _task_page(offset, due)


def get_completed_tasks(offset: int = 0) -> str:
    """
    Consulte 5 tâches terminées.

    Args:
        offset: Décalage de pagination (0, 5, 10…).
    """
    return _task_page(offset, completed=True)


def _task_page(offset: int, due: date | None = None, *, completed: bool = False) -> str:
    if type(offset) is not int or not 0 <= offset <= 100000:
        raise ValueError("Le décalage doit être un entier entre 0 et 100000.")
    with _connect() as connection:
        rows = connection.execute(
            "SELECT id, content, due_date, completed_at FROM tasks WHERE "
            + ("completed_at IS NOT NULL " if completed else "completed_at IS NULL ")
            + ("AND due_date = ? " if due is not None else "")
            + ("ORDER BY completed_at DESC, id DESC " if completed else "ORDER BY due_date, id ")
            + "LIMIT ? OFFSET ?",
            ((due.isoformat(),) if due is not None else ()) + (RESULT_LIMIT + 1, offset),
        ).fetchall()
    if not rows:
        return "Aucune tâche terminée sur cette page." if completed else "Aucune tâche sur cette page."
    lines = [
        f"Tâche {row['id']}, prévue le {date.fromisoformat(row['due_date']):%d/%m/%Y}"
        + (f", terminée le {datetime.fromisoformat(row['completed_at']).astimezone():%d/%m/%Y à %H:%M}"
           if completed else "")
        + f" : {row['content']}"
        for row in rows[:RESULT_LIMIT]
    ]
    if len(rows) > RESULT_LIMIT:
        scope = " terminées" if completed else (f" du {due:%d/%m/%Y}" if due is not None else "")
        lines.append(
            f"Suite disponible : demandez les tâches{scope} "
            f"à partir du décalage {offset + RESULT_LIMIT}."
        )
    return "\n".join(lines)


def _select_rows(connection: sqlite3.Connection, table: str, text: str,
                 *, pending_only: bool = False) -> list[sqlite3.Row]:
    if text.isascii() and text.isdecimal():
        return connection.execute(
            f"SELECT * FROM {table} WHERE id = ?", (text,),
        ).fetchall()
    return connection.execute(
        f"SELECT * FROM {table} WHERE instr(search_key(content), ?) > 0 "
        + ("AND completed_at IS NULL " if pending_only else "")
        + "ORDER BY id DESC LIMIT ?",
        (_search_key(text), RESULT_LIMIT + 1),
    ).fetchall()


def complete_task(selector: str) -> str:
    """
    Marque une tâche unique comme terminée sans confirmation.

    Args:
        selector: Numéro ou extrait exact copié de la demande.
    """
    text = validate_text(selector, "Le numéro ou le texte recherché", MAX_QUERY_LENGTH)
    with _connect() as connection:
        # Verrouiller avant la résolution pour ne pas agir sur une sélection devenue ambiguë.
        connection.execute("BEGIN IMMEDIATE")
        rows = _select_rows(connection, "tasks", text, pending_only=True)
        if not rows:
            return "Aucune tâche à faire correspondante ; aucune modification."
        if len(rows) > 1:
            choices = "; ".join(
                f"Tâche {row['id']}, prévue le "
                f"{date.fromisoformat(row['due_date']):%d/%m/%Y} : {row['content']}"
                for row in rows[:RESULT_LIMIT]
            )
            more = " D'autres correspondances existent." if len(rows) > RESULT_LIMIT else ""
            return (
                f"Plusieurs tâches correspondent : {choices}.{more} Aucune modification. "
                "Quel numéro de tâche veux-tu marquer comme terminé ?"
            )
        row = rows[0]
        if row["completed_at"] is not None:
            return f"Tâche {row['id']} déjà terminée : {row['content']}. Aucune modification."
        connection.execute(
            "UPDATE tasks SET completed_at = ? WHERE id = ?",
            (datetime.now(timezone.utc).isoformat(), row["id"]),
        )
    return f"Tâche {row['id']} terminée : {row['content']}"


def _delete(selector: str, *, task: bool, confirm: Callable[[str], bool]) -> str:
    text = validate_text(selector, "Le numéro ou le texte recherché", MAX_QUERY_LENGTH)
    table, label = ("tasks", "Tâche") if task else ("notes", "Note")
    with _connect() as connection:
        rows = _select_rows(connection, table, text)
    if not rows:
        return f"Aucune {label.casefold()} correspondante ; aucune suppression."
    if len(rows) > 1:
        choices = "; ".join(f"{label} {row['id']} : {row['content']}" for row in rows[:RESULT_LIMIT])
        more = " D'autres correspondances existent." if len(rows) > RESULT_LIMIT else ""
        return (
            f"Plusieurs correspondances : {choices}.{more} Aucune suppression. "
            f"Précisez « supprime la {label.casefold()} numéro … »."
        )
    row = rows[0]
    description = f"{label} {row['id']} : {row['content']}"
    if task:
        description += f", prévue le {date.fromisoformat(row['due_date']):%d/%m/%Y}"
    if not confirm(description):
        return f"Suppression de la {label.casefold()} {row['id']} annulée."
    # Ne pas garder de transaction pendant l'écoute, ni supprimer une version modifiée.
    with _connect() as connection:
        cursor = connection.execute(
            f"DELETE FROM {table} WHERE id = ? AND content = ? AND created_at = ?"
            + (" AND due_date = ? AND completed_at IS ?" if task else ""),
            (row["id"], row["content"], row["created_at"])
            + ((row["due_date"], row["completed_at"]) if task else ()),
        )
        deleted = cursor.rowcount
    if deleted != 1:
        return f"{label} modifiée ou déjà supprimée ; aucune suppression effectuée par cette demande."
    return f"{label} {row['id']} supprimée."


def delete_note(selector: str, *, confirm: Callable[[str], bool]) -> str:
    return _delete(selector, task=False, confirm=confirm)


def delete_task(selector: str, *, confirm: Callable[[str], bool]) -> str:
    return _delete(selector, task=True, confirm=confirm)


def _ensure_empty_text(value: object, name: str, action: str) -> None:
    if value is None:
        return
    if not isinstance(value, str):
        raise ValueError(f"{name} doit être un texte.")
    if value.strip():
        raise ValueError(f"L'action {action} n'accepte pas {name}.")


def _validate_offset(offset: object, *, allowed: bool, action: str) -> int:
    if offset is None:
        return 0
    if type(offset) is not int or not 0 <= offset <= MAX_OFFSET:
        raise ValueError(f"offset doit être un entier entre 0 et {MAX_OFFSET}.")
    if not allowed and offset != 0:
        raise ValueError(f"L'action {action} n'accepte pas offset.")
    return offset


def validate_note_arguments(
    action: object,
    *,
    content: object = "",
    query: object = "",
    selector: object = "",
) -> tuple[str, str, str, str]:
    if not isinstance(action, str) or action not in NOTE_ACTIONS:
        raise ValueError(
            "Action de note inconnue ; attendues : add, recent, search ou delete."
        )
    if action == "add":
        clean_content = validate_text(content, "content", MAX_NOTE_LENGTH)
        _ensure_empty_text(query, "query", action)
        _ensure_empty_text(selector, "selector", action)
        return action, clean_content, "", ""
    if action == "recent":
        _ensure_empty_text(content, "content", action)
        _ensure_empty_text(query, "query", action)
        _ensure_empty_text(selector, "selector", action)
        return action, "", "", ""
    if action == "search":
        _ensure_empty_text(content, "content", action)
        clean_query = validate_text(query, "query", MAX_QUERY_LENGTH)
        _ensure_empty_text(selector, "selector", action)
        return action, "", clean_query, ""
    _ensure_empty_text(content, "content", action)
    _ensure_empty_text(query, "query", action)
    clean_selector = validate_text(selector, "selector", MAX_QUERY_LENGTH)
    return action, "", "", clean_selector


def validate_task_arguments(
    action: object,
    *,
    content: object = "",
    due_date: object = "",
    selector: object = "",
    offset: object = 0,
) -> tuple[str, str, str, str, int]:
    if not isinstance(action, str) or action not in TASK_ACTIONS:
        raise ValueError(
            "Action de tâche inconnue ; attendues : add, today, list, "
            "for_date, complete, completed ou delete."
        )
    paginated = action in {"list", "for_date", "completed"}
    clean_offset = _validate_offset(offset, allowed=paginated, action=action)
    if action == "add":
        clean_content = validate_text(content, "content", MAX_NOTE_LENGTH)
        clean_due = validate_text(due_date, "due_date", 40)
        resolve_due_date(clean_due)
        _ensure_empty_text(selector, "selector", action)
        return action, clean_content, clean_due, "", 0
    if action in {"today", "list", "completed"}:
        _ensure_empty_text(content, "content", action)
        _ensure_empty_text(due_date, "due_date", action)
        _ensure_empty_text(selector, "selector", action)
        return action, "", "", "", clean_offset
    if action == "for_date":
        _ensure_empty_text(content, "content", action)
        clean_due = validate_text(due_date, "due_date", 40)
        resolve_due_date(clean_due)
        _ensure_empty_text(selector, "selector", action)
        return action, "", clean_due, "", clean_offset
    _ensure_empty_text(content, "content", action)
    _ensure_empty_text(due_date, "due_date", action)
    clean_selector = validate_text(selector, "selector", MAX_QUERY_LENGTH)
    return action, "", "", clean_selector, 0


def manage_notes(
    action: str,
    content: str = "",
    query: str = "",
    selector: str = "",
    *,
    confirm: Callable[[str], bool],
) -> str:
    valid_action, clean_content, clean_query, clean_selector = validate_note_arguments(
        action, content=content, query=query, selector=selector,
    )
    if valid_action == "add":
        return add_note(clean_content)
    if valid_action == "recent":
        return get_recent_notes()
    if valid_action == "search":
        return search_notes(clean_query)
    return delete_note(clean_selector, confirm=confirm)


def manage_tasks(
    action: str,
    content: str = "",
    due_date: str = "",
    selector: str = "",
    offset: int = 0,
    *,
    confirm: Callable[[str], bool],
) -> str:
    valid_action, clean_content, clean_due, clean_selector, clean_offset = validate_task_arguments(
        action, content=content, due_date=due_date, selector=selector, offset=offset,
    )
    if valid_action == "add":
        return add_task(clean_content, clean_due)
    if valid_action == "today":
        return get_today_tasks()
    if valid_action == "list":
        return get_tasks(clean_offset)
    if valid_action == "for_date":
        return get_tasks_for_date(clean_due, clean_offset)
    if valid_action == "complete":
        return complete_task(clean_selector)
    if valid_action == "completed":
        return get_completed_tasks(clean_offset)
    return delete_task(clean_selector, confirm=confirm)
