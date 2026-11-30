"""Lockstep volume run: many random seeds in parallel, until a retirement target or a time
budget is reached (plan: 10 million compared retirements before tapeout).

    cd test/lockstep && ../../pex/bin/python volume.py                 # defaults below
    TARGET=10000000 HOURS=8 JOBS=4 CYCLES=20000 ../../pex/bin/python volume.py

Builds once, then runs each seed as its own simulator process (JOBS at a time). Every seed's
log stays in sim_build/volume/<seed>.log; the running total goes to sim_build/volume.json,
so a stopped run can be read (and is resumed: seeds already logged are counted, not re-run).
A failing seed is reported at the end with its replay command; the run carries on, so one
mismatch doesn't hide others. Exit status is 1 if any seed failed.

Run it from a git worktree at a fixed commit, not from a tree you are editing: every seed
re-checks the sources (the cocotb runner rebuilds when one changes) and imports sw/pexsim
afresh, so an edit made during the run silently changes what later seeds test.

    git worktree add --detach ../pex_vol HEAD && ln -s $PWD/pex ../pex_vol/pex
    cd ../pex_vol/test/lockstep && JOBS=4 ../../pex/bin/python volume.py"""
import concurrent.futures as cf
import json
import os
import pathlib
import random
import re
import sys
import time

from test_lockstep import BUILD, HERE, build

TARGET = int(os.environ.get("TARGET", "10000000"))
HOURS = float(os.environ.get("HOURS", "8"))
JOBS = int(os.environ.get("JOBS", "4"))
CYCLES = os.environ.get("CYCLES", "20000")
LOGS = BUILD / "volume"
SUMMARY = BUILD / "volume.json"
RE_DONE = re.compile(r"SEED=(\d+): (\d+) retirements compared over (\d+) cycles")
RE_COV = re.compile(r"COVERAGE (.*)")


def run_one(seed):
    """One seed in its own process; returns (seed, retirements, cycles, coverage, ok)."""
    log = LOGS / f"{seed}.log"
    work = LOGS / "work" / str(os.getpid())           # the sim's cwd (tb.fst) per worker
    work.mkdir(parents=True, exist_ok=True)
    build().test(                                     # up to date: main() built it
        hdl_toplevel="tb", test_module="lockstep", build_dir=BUILD, test_dir=work,
        results_xml=str(LOGS / f"{seed}.xml"), log_file=str(log),
        extra_env={"SEED": str(seed), "CYCLES": CYCLES})
    return parse(seed, log.read_text())


def parse(seed, text):
    m = RE_DONE.search(text)
    c = RE_COV.search(text)
    ok = m is not None and "FAIL=0" in text
    return (seed, int(m.group(2)) if m else 0, int(m.group(3)) if m else 0,
            c.group(1).strip() if c else "", ok)


def main():
    build()
    LOGS.mkdir(parents=True, exist_ok=True)
    # resume: count seeds already logged
    done = {}
    for log in LOGS.glob("*.log"):
        r = parse(int(log.stem), log.read_text())
        if r[1]:
            done[r[0]] = r
    total = sum(r[1] for r in done.values())
    fails = [r[0] for r in done.values() if not r[4]]
    t_end = time.time() + HOURS * 3600
    print(f"resuming with {len(done)} seeds, {total} retirements" if done else "starting", flush=True)
    rng = random.Random()
    with cf.ProcessPoolExecutor(JOBS) as pool:
        running = set()
        while True:
            while len(running) < JOBS and total < TARGET and time.time() < t_end:
                running.add(pool.submit(run_one, rng.randrange(2**32)))
            if not running:
                break
            finished, running = cf.wait(running, return_when=cf.FIRST_COMPLETED)
            for fut in finished:
                seed, ret, cyc, cov, ok = fut.result()
                done[seed] = (seed, ret, cyc, cov, ok)
                total += ret
                if not ok:
                    fails.append(seed)
                    print(f"FAIL seed {seed}: replay with SEED={seed} CYCLES={CYCLES} "
                          f"python -m pytest -q -k one", flush=True)
            SUMMARY.write_text(json.dumps({"seeds": len(done), "retirements": total,
                                           "cycles": sum(r[2] for r in done.values()),
                                           "failed": fails, "cycles_per_seed": CYCLES}, indent=1))
            print(f"{len(done)} seeds, {total} retirements, {len(fails)} failed", flush=True)
    print(f"done: {len(done)} seeds, {total} retirements compared, failed seeds: {fails or 'none'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
