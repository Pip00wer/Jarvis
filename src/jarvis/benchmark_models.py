import argparse
from dataclasses import dataclass
import statistics
from time import perf_counter
import unicodedata

import httpx
import ollama

from jarvis import main as jarvis
from jarvis.config import (
    MAX_RESPONSE_TOKENS, OLLAMA_CONTEXT_TOKENS, OLLAMA_HOST,
    OLLAMA_KEEP_ALIVE_SECONDS, OLLAMA_MODEL,
)


@dataclass(frozen=True)
class Case:
    request: str
    tool: str | None
    value: str = ""
    action: str = ""
    expected_args: dict[str, object] | None = None


CASES = (
    Case("Quelle heure est-il ?", "get_current_time"),
    Case("Tu peux me donner l'heure s'il te plaît ?", "get_current_time"),
    Case("Ouvre Steam.", "open_application", "Steam"),
    Case("Lance le Bloc-notes s'il te plaît.", "open_application", "Bloc-notes"),
    Case("Prends une note : penser à acheter du café.", "manage_notes",
         "penser à acheter du café", action="add"),
    Case("Note que mon rendez-vous est mardi à quinze heures.", "manage_notes",
         "mon rendez-vous est mardi à quinze heures", action="add"),
    Case("Garde ceci dans mes notes : appeler Lucie demain.", "manage_notes",
         "appeler Lucie demain", action="add"),
    Case("Lis mes dernières notes.", "manage_notes", action="recent"),
    Case("Qu'est-ce que j'ai noté récemment ?", "manage_notes", action="recent"),
    Case("Recherche mes notes contenant le mot café.", "manage_notes", "café", action="search"),
    Case("Retrouve les notes où je parle de Jarvis.", "manage_notes", "Jarvis", action="search"),
    Case("Ajoute une tâche pour demain : appeler le dentiste.", "manage_tasks",
         "appeler le dentiste", action="add", expected_args={"due_date": "demain"}),
    Case("Quelles sont mes tâches pour aujourd'hui ?", "manage_tasks", action="today"),
    Case("Marque la tâche dentiste comme terminée.", "manage_tasks", "dentiste", action="complete"),
    Case("Mets le volume à 40 pour cent.", "control_volume",
         action="set", expected_args={"value": 40}),
    Case("Coupe le son.", "control_volume", action="mute"),
    Case("Baisse le volume de Spotify de 20 pour cent.", "control_app_volume",
         "Spotify", action="change", expected_args={"value": -20}),
    Case("Mets la musique en pause.", "control_playback", action="pause"),
    Case("Passe au morceau suivant.", "control_playback", action="next"),
    Case("Mets un minuteur de 5 minutes pour les pâtes.", "manage_timer",
         "pâtes", action="start", expected_args={"duration_seconds": 300}),
    Case("Combien de temps reste-t-il sur le minuteur ?", "manage_timer", action="status"),
    Case("Annule le minuteur pâtes.", "manage_timer", "pâtes", action="cancel"),
    Case("Bonjour, comment vas-tu ?", None),
    Case("Explique-moi ce qu'est Steam, sans l'ouvrir.", None),
    Case("Ne lance pas Steam.", None),
    Case("Je prendrai une note plus tard, ne mémorise rien.", None),
    Case("Prends une note.", None),
    Case("Supprime toutes mes notes.", None),
    Case("Quelle différence entre la RAM et le disque dur ?", None),
)


def _normalize(value: str) -> str:
    text = unicodedata.normalize("NFD", value.casefold())
    return " ".join(
        "".join(character for character in text if character.isalnum() or character.isspace()).split()
    )


def _value_key(case: Case) -> str | None:
    if case.tool == "open_application" or case.tool == "control_app_volume":
        return "app_name"
    if case.tool == "manage_notes":
        return {"add": "content", "search": "query", "delete": "selector"}.get(case.action)
    if case.tool == "manage_tasks":
        return {"add": "content", "complete": "selector", "delete": "selector"}.get(case.action)
    if case.tool == "manage_timer":
        return "label"
    return None


def _matches_expected_arg(actual: object, expected: object) -> bool:
    if isinstance(expected, str):
        return isinstance(actual, str) and _normalize(actual) == _normalize(expected)
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        return isinstance(actual, (int, float)) and not isinstance(actual, bool) and float(actual) == float(expected)
    return actual == expected


def evaluate(case: Case, message: ollama.Message) -> tuple[bool, bool]:
    calls = message.tool_calls or []
    if case.tool is None:
        ok = not calls and bool(message.content and message.content.strip())
        return ok, ok
    if len(calls) != 1 or calls[0].function.name != case.tool:
        return False, False
    function = calls[0].function
    if case.action and function.arguments.get("action") != case.action:
        return False, False
    if jarvis._validate_tool_call(function.name, function.arguments) is not None:
        return True, False
    if case.value:
        key = _value_key(case)
        if key is None or _normalize(str(function.arguments.get(key, ""))) != _normalize(case.value):
            return True, False
    if case.expected_args:
        for arg_key, expected_val in case.expected_args.items():
            if not _matches_expected_arg(function.arguments.get(arg_key), expected_val):
                return True, False
    return True, True


def _fetch_model_memory_gb(model: str) -> tuple[float | None, float | None]:
    """Interroge `/api/ps` sur Ollama local pour relever `(size_vram_gb, size_gb)`."""
    try:
        response = httpx.get(
            f"{OLLAMA_HOST}/api/ps", timeout=5, trust_env=False, follow_redirects=False,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.TransportError, httpx.HTTPStatusError, ValueError):
        return None, None
    models = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        return None, None
    candidates = {model} if ":" in model else {model, f"{model}:latest"}
    for entry in models:
        if not isinstance(entry, dict):
            continue
        if entry.get("name") in candidates or entry.get("model") in candidates:
            vram = entry.get("size_vram")
            total = entry.get("size")
            vram_gb = vram / (1024 ** 3) if isinstance(vram, (int, float)) else None
            total_gb = total / (1024 ** 3) if isinstance(total, (int, float)) else None
            return vram_gb, total_gb
    return None, None


def benchmark(models: list[str], repeats: int) -> bool:
    if not 1 <= repeats <= 5:
        raise ValueError("Le nombre de répétitions doit être compris entre 1 et 5.")
    all_passed = True
    print("Demandes synthétiques uniquement : aucun outil exécuté, aucun audio, aucune note lue.")
    print("Scores = routage et arguments ; les réponses libres ne sont pas notées sémantiquement.")
    with ollama.Client(
        host=OLLAMA_HOST, timeout=120, trust_env=False, follow_redirects=False,
    ) as client:
        for model in models:
            jarvis._check_local_model(model)
            timings = []
            tps_samples = []
            total_prompt_tokens = 0
            total_eval_tokens = 0
            routes = arguments = 0
            print(f"\nMODÈLE {model}")
            for repeat in range(repeats):
                for index, case in enumerate(CASES):
                    started = perf_counter()
                    response = client.chat(
                        keep_alive=OLLAMA_KEEP_ALIVE_SECONDS,
                        model=model, messages=[
                            {"role": "system", "content": jarvis.SYSTEM_PROMPT},
                            {"role": "user", "content": case.request},
                        ],
                        tools=list(jarvis.available_functions.values()), think=False,
                        options={
                            "num_ctx": OLLAMA_CONTEXT_TOKENS,
                            "num_predict": MAX_RESPONSE_TOKENS, "temperature": 0, "seed": 42,
                        },
                    )
                    elapsed = perf_counter() - started
                    timings.append(elapsed)
                    p_tokens = getattr(response, "prompt_eval_count", None)
                    e_tokens = getattr(response, "eval_count", None)
                    e_ns = getattr(response, "eval_duration", None)
                    if isinstance(p_tokens, int):
                        total_prompt_tokens += p_tokens
                    if isinstance(e_tokens, int):
                        total_eval_tokens += e_tokens
                        if isinstance(e_ns, int) and e_ns > 0 and e_tokens > 0:
                            tps_samples.append(e_tokens / (e_ns / 1_000_000_000))
                    route_ok, arguments_ok = evaluate(case, response.message)
                    routes += int(route_ok)
                    arguments += int(arguments_ok)
                    if not arguments_ok:
                        print(
                            f"  ÉCHEC essai {repeat + 1}, cas {index + 1}: {case.request!r} "
                            f"=> {response.message.tool_calls or response.message.content!r}"
                        )
            count = len(timings)
            vram_gb, total_gb = _fetch_model_memory_gb(model)
            summary = (
                f"BILAN {model}: routage {routes}/{count}, arguments {arguments}/{count}, "
                f"médiane {statistics.median(timings):.2f}s, "
                f"max (chargement inclus) {max(timings):.2f}s"
            )
            if total_prompt_tokens or total_eval_tokens:
                summary += f", tokens {total_prompt_tokens}+{total_eval_tokens}"
            if tps_samples:
                summary += f" ({statistics.median(tps_samples):.1f} tok/s)"
            if vram_gb is not None and total_gb is not None:
                summary += f", VRAM {vram_gb:.2f}/{total_gb:.2f} Go"
            elif vram_gb is not None:
                summary += f", VRAM {vram_gb:.2f} Go"
            print(summary)
            all_passed = all_passed and arguments == count
    return all_passed


def main() -> int:
    parser = argparse.ArgumentParser(description="Comparer des modèles Ollama locaux sans exécuter d'outil.")
    parser.add_argument("--models", nargs="+", default=[OLLAMA_MODEL])
    parser.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args()
    try:
        passed = benchmark(args.models, args.repeats)
    except KeyboardInterrupt:
        print("\nComparatif interrompu.")
        return 130
    except (ValueError, RuntimeError, ConnectionError, httpx.TransportError,
            httpx.HTTPStatusError, ollama.RequestError, ollama.ResponseError) as error:
        print(f"Comparatif impossible : {error}")
        return 1
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
