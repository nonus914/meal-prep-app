import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

# --- CONFIGURATION ---
# Adapte le flag d'approbation automatique selon ce que `antigravity --help` t'a affiché
ANTIGRAVITY_CMD = ["antigravity", "--yes", "--prompt"]
MAX_RETRIES = 4
PROJECT_DIR = Path.cwd()


@dataclass
class BuildStep:
    name: str
    prompt: str
    verify_cmd: List[str]
    expected_files: List[str] = field(default_factory=list)


STEPS: List[BuildStep] = [
    BuildStep(
        name="1. Base de données SQLite (Ciqual + Enseignes + Régimes)",
        prompt=(
            "Crée le dossier backend/ avec Python, FastAPI, Pydantic v2 et SQLite. "
            "Crée backend/seed.py qui génère backend/mealprep.db contenant ~120 ingrédients courants "
            "de supermarché français avec : nom, kcal/100g, protéines/100g, glucides/100g, lipides/100g "
            "(valeurs Ciqual), rayon (Fruits & Légumes, Boucherie/Poissonnerie, Frais, Épicerie, Surgelés), "
            "tags de compatibilité (halal, vegetarien, sans_poisson, sans_porc), prix moyen au kg, "
            "et coefficients de prix par enseigne (Lidl, Leclerc, Carrefour, Intermarché, Auchan, Aldi)."
        ),
        verify_cmd=[sys.executable, "backend/seed.py"],
        expected_files=["backend/seed.py", "backend/mealprep.db"],
    ),
    BuildStep(
        name="2. Backend FastAPI + Moteur Gemini auto-corrigé",
        prompt=(
            "Crée backend/main.py (FastAPI + CORS activé) et backend/ai_engine.py utilisant google-genai "
            "avec Structured Outputs (Pydantic strict). "
            "Implémente une boucle d'auto-correction (max 3 essais) qui génère 12 recettes variées selon : "
            "enseigne, budget semaine, nombre de personnes, jours/repas, calories cibles, protéines min, "
            "régimes stricts (halal, végétarien, etc.), aliments favoris et exclusions strictes. "
            "Chaque recette inclut : ingrédients avec grammages exacts, macros calculées par le code, "
            "coût estimé, étapes numérotées détaillées, et liens de recherche YouTube/Google Images. "
            "Ajoute les routes : POST /api/generate-recipes, GET /api/ingredients, "
            "PUT /api/ingredients/{id}/price, POST /api/shopping-list (vue par recette + vue globale "
            "agrégée par rayon). Crée backend/test_api.py avec des tests pytest qui passent sans appel réseau."
        ),
        verify_cmd=[sys.executable, "-m", "pytest", "backend/test_api.py"],
        expected_files=["backend/main.py", "backend/ai_engine.py", "backend/test_api.py"],
    ),
    BuildStep(
        name="3. Frontend React + Vite + Tailwind CSS",
        prompt=(
            "Crée le dossier frontend/ avec React, Vite et Tailwind CSS (en français, mobile-first). "
            "Connecte-le à http://localhost:8000. Implémente 4 écrans fluides : "
            "1) Configuration : enseigne, budget max, nombre de personnes, grille des repas de la semaine, "
            "objectifs kcal/protéines, régimes (halal, végétarien...), tags aimés/exclus. "
            "2) Vivier de recettes : affichage des 12 recettes proposées avec barre de suivi budget et macros "
            "en temps réel, filtres, bouton 'Ajouter à ma semaine' et 'Remplir automatiquement'. "
            "3) Fiche recette détaillée : macros par portion, ingrédients + prix, étapes précises, "
            "boutons vers tutoriel vidéo YouTube et photos du plat. "
            "4) Liste de courses double vue : onglet 'Par recette' et onglet 'Semaine complète' agrégée "
            "par rayon avec cases à cocher et total vs budget."
        ),
        verify_cmd=["npm", "run", "build"],
        expected_files=["frontend/package.json"],
    ),
]


def run_command(cmd: List[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=(sys.platform == "win32"),
    )


def verify_step(step: BuildStep) -> tuple[bool, str]:
    missing = [f for f in step.expected_files if not (PROJECT_DIR / f).exists()]
    if missing:
        return False, f"Fichiers manquants : {', '.join(missing)}"

    cwd = PROJECT_DIR / "frontend" if step.verify_cmd[0] == "npm" else PROJECT_DIR

    # Installe les dépendances npm automatiquement avant le build frontend
    if step.verify_cmd[0] == "npm" and not (cwd / "node_modules").exists():
        run_command(["npm", "install"], cwd=cwd)

    result = run_command(step.verify_cmd, cwd=cwd)
    if result.returncode != 0:
        stdout = (result.stdout or "")[-1500:]
        stderr = (result.stderr or "")[-1500:]
        error_log = f"STDOUT:\n{stdout}\nSTDERR:\n{stderr}"
        return False, f"Échec de `{' '.join(step.verify_cmd)}` (code {result.returncode}):\n{error_log}"

    return True, "OK"


def run_autopilot():
    for step in STEPS:
        print(f"\n=== Démarrage : {step.name} ===")
        current_prompt = step.prompt

        for attempt in range(1, MAX_RETRIES + 1):
            print(f"[{step.name}] Tentative {attempt}/{MAX_RETRIES}...")
            cli_res = run_command(ANTIGRAVITY_CMD + [current_prompt], cwd=PROJECT_DIR)
            if cli_res.returncode != 0:
                err = cli_res.stderr or cli_res.stdout or "Erreur inconnue"
                print(f"Erreur CLI : {err[:500]}")

            ok, report = verify_step(step)
            if ok:
                print(f"[SUCCÈS] {step.name} validée.")
                break

            print("[ERREUR DÉTECTÉE] Réinjection automatique du rapport d'erreur...")
            current_prompt = (
                f"L'étape '{step.name}' a échoué lors de la vérification automatique.\n"
                f"Rapport d'erreur exact :\n{report}\n\n"
                f"Corrige le code directement sans poser de question pour que "
                f"`{' '.join(step.verify_cmd)}` réussisse."
            )
        else:
            print(f"\n[ARRÊT] Limite de {MAX_RETRIES} essais atteinte sur : {step.name}.")
            sys.exit(1)

    print("\n=== PROJET TERMINÉ ET VALIDÉ EN AUTOPILOTE ===")


if __name__ == "__main__":
    run_autopilot()