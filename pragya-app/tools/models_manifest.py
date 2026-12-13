"""Write models/manifest.json (every model file and its size) so each laptop can check its copy is complete.

    python tools/models_manifest.py            (uses ./models)
    python tools/models_manifest.py D:\\models  (a pendrive)

Run it after any model is added or replaced. Pragati compares the copied folder with this list at start
and the pilot check names any missing or half-copied file.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pragya.winfix import check_models, write_manifest  # noqa: E402

models = Path(sys.argv[1] if len(sys.argv) > 1 else "models")
if not models.is_dir():
    sys.exit(f"{models} is not a folder")
if len(sys.argv) > 2 and sys.argv[2] == "--check":
    problems = check_models(models)
    print("\n".join(problems) or "All model files are complete.")
    sys.exit(1 if problems else 0)
data = write_manifest(models)
total = sum(data["files"].values())
print(f"{models / 'manifest.json'}: {len(data['files'])} files, {total / 1e9:.2f} GB")
