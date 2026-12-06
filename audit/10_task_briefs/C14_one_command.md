# C14 - One command for pipeline and tests (owner: 鄞永力, est. 1 h, Jan 8)

## Goal
One command rebuilds everything and checks it:
- the pipeline;
- the unit tests;
- the audit tests against real data.

## Files
- `src/youbike_patterns/cli.py`: add a `ybp all` subcommand. Alternatively, add a root `Makefile` with an `all` target; pick one, not both.
- `README.md`: only the Development section.

## Behaviour
`ybp run`, then `pytest`, then `pytest -m audit`. Stop at the first failure, and pass on its exit code. Print the time each step took.

## Acceptance test
- **On a machine with `data/raw/`:** the command exits 0 and the output shows `77 passed`, then `101 passed, 14 xfailed`. These are today's counts; they rise as tasks add tests.
- **Failure handling:** a deliberately broken test makes the command exit non-zero.

## Values to match
None new. The test counts above were measured on `audit/claude` (`audit/09_verification_h.md`, `audit/08_verification_g.md` §6).

## Pitfalls
- **CI.** `pytest -m audit` needs the real data, so CI cannot run `ybp all`. Keep CI as it is.
- **Runtime.** The pipeline takes about 40 minutes. Do not add `ybp all` to a pre-commit hook.
- **Shared files.** `cli.py` has a test (`tests/test_cli.py::test_every_stage_is_exposed`); update it. `README.md` is also edited by C1–C6. Keep your diff in Development and rebase on `main` before the PR.
