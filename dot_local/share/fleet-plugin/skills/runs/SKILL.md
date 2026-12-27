---
name: runs
description: List or fetch finished runs of the fleet's task queue (pueue) on any machine, with their verdicts and log tails. Use when asked whether a queued suite, build or check passed, what a past task printed, or which runs failed.
---

# Fleet runs

Every workstation runs long jobs through pueue. When a task finishes, pueue's callback
(`pueue_ledger_record`) writes one record for it, keeps it on that machine in
`~/.local/state/pueue_ledger/records.jsonl` and publishes it to the hub. The hub keeps
every record of every machine, so you can read any machine's runs from anywhere.

## A record

One JSON object per finished task:
`{v, machine, id, group, label, command, path, created_at, start, end, duration_s, result, exit_code, tail, recorded_at}`.
`machine` is the short host name in lowercase; `id` is pueue's task number on that machine; `path` is the
working directory; `result` is `Success`, `Failed`, `Killed` or another pueue verdict;
`exit_code` is 0 for Success, the code for Failed, null otherwise; `tail` is the last 50
lines of output. Times are the machine's own, with an offset; `recorded_at` is UTC.

## Commands

```
fleet <me> runs [--machine M] [--group G] [--label TEXT] [--since DURATION] [--failed] [--json] [N]
fleet <me> run <machine> <id> [--json]
```

`runs` prints the newest N runs (default 20) of the last 30 days, or of `--since`
(`2h`, `7d`, `90d`), one line each: end time, machine, id, group, result and exit code,
duration, label. `--label` matches a part of the label, in any case. `--failed` keeps
everything that is not Success. `run` prints one record, field by field, then its tail.
`--json` prints the records as JSON lines instead.

```
fleet <me> runs --failed --since 7d
fleet <me> runs --machine <machine> --label "#1003" --json
fleet <me> run <machine> 42
```

## The full log

The tail is all the hub keeps. Its last lines name the runner's own log file on that
machine. While the task still exists there, `pueue log <id>` on that machine prints its
whole output. A shell whose `PUEUE_WORKER_ID` is set runs inside a pueue task.

## Retention

The ledger is kept for good: on the hub and in each machine's `records.jsonl`. A finished
task stays in pueue's own list, with its raw log, for an hour after its end; then the
callback takes it off by itself, and only the record and its tail remain. Nobody needs to
look at the queue before a run: add the command to its group and wait for your own task
(`pueue add --group G`, `pueue wait ID`); the group's limit does the rest. An older run is
read from the ledger. A script that needs one fact of the queue asks for exactly that
(`--json` through `jq`) and prints only that.

## Waiting records

A record the hub did not take waits in `~/.local/state/pueue_ledger/unsent.jsonl` on its
machine and goes out with the next finished task there. On a Mac the daemon itself cannot
reach the hub (macOS keeps a launchd-started program off the local network); there the
`pueue` command is a small wrapper that sends the waiting records from the terminal's side
on every call, and `pueue add` leaves a waiter behind that sends the new task's record when
it finishes. By hand: `pueue_ledger_record --flush` prints how many it sent and how many wait.

## Labels

A label is free text given at `pueue add --label`. It is the filter key, so put in it what
you will search for later: the pull request and the purpose, as in `suite #1003 round 1`.
