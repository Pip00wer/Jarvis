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
    if not case.value:
        return True, True
    if case.tool == "open_application":
        key = "app_name"
    elif case.tool == "manage_notes":
        key = {"add": "content", "search": "query", "delete": "selector"}[case.action]
    else:
        return True, False
    return True, _normalize(function.arguments[key]) == _normalize(case.value)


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
                    route_ok, arguments_ok = evaluate(case, response.message)
                    routes += int(route_ok)
                    arguments += int(arguments_ok)
                    if not arguments_ok:
                        print(
                            f"  ÉCHEC essai {repeat + 1}, cas {index + 1}: {case.request!r} "
                            f"=> {response.message.tool_calls or response.message.content!r}"
                        )
            count = len(timings)
            print(
                f"BILAN {model}: routage {routes}/{count}, arguments {arguments}/{count}, "
                f"médiane {statistics.median(timings):.2f}s, "
                f"max (chargement inclus) {max(timings):.2f}s"
            )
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
