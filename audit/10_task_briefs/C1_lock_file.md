# C1 - Lock file at the repo root (owner: 鄞永力, est. 1 h, ★ Dec 14)

## Goal
Anyone, CI included, installs exactly the package versions that reproduced the results.

## Files
- `requirements-lock.txt` (new, at the repo root);
- `README.md` (Quick start section only);
- `.github/workflows/ci.yml` (install step only).

## Steps
1. Start from `audit/env/requirements-lock.txt`: 46 pinned packages, Python 3.12.10, PySpark 4.3.0, pandas 2.3.3, numpy 2.4.6. Copy it to the root. If C2 has already added `statsmodels` to `pyproject.toml`, regenerate the lock with `pip freeze --exclude-editable` in a clean venv instead.
2. README Quick start: run `pip install -r requirements-lock.txt` and then `pip install -e . --no-deps`. State that Java 21 is the CI version and that Java 25 has also been checked to work.
3. CI: install from the lock file, then run `pip install -e . --no-deps`.

## Acceptance test
- In a fresh venv, `pip install -r requirements-lock.txt && pip install -e . --no-deps` succeeds.
- `pytest` gives **77 passed** (115 audit tests skipped). CI is green.

## Value to match
None. This is environment only. The audit's reproduction ran on this exact lock (`audit/logs/step2_*.log`).

## Pitfalls
- `pip freeze` in a venv with the editable package installed adds a `-e` line. Use `--exclude-editable`.
- The lock is Windows-built. If CI (Ubuntu) fails on a platform-specific package, note which one and pin it with an environment marker. Do not loosen the other pins.
- Shared files: `README.md` is also edited by C2, C3, C4, C6 and C14. Keep your diff inside "Quick start" and rebase on `main` before the PR.
