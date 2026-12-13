# BoundedJVM-Py

Java 11+ host runner and watchdog around Jython 2.7.4 scripts enforcing wall-clock deadlines, pattern-based policy screening, and JVM-host telemetry.

---

## Why It Exists

Embedding Python inside a Java application normally faces two problems: spawning an external `python3` OS process per invocation adds process-creation latency, while running Jython directly inside a host JVM provides no built-in execution timeout or guard against unsafe modules (`os`, `subprocess`, `sys.exit()`). `BoundedJVM-Py` embeds Jython inside a reusable Java supervisor (`BoundedPyHost`) that enforces `--max-ms` deadlines with a watchdog timer (`ScheduledExecutorService`), pre-screens source code under `--strict-host`, and records `HostTelemetry` counters across `--repeat` runs. *(No cold OS-spawn vs. warm-JVM benchmark was run in this session.)*

---

## Quick Start

### Prerequisites
* Linux or WSL2
* **Java 11+** (`java`, `javac` — required for `Files.readString()`; **OpenJDK 17+** recommended; JDK 11–19 needed if relying on the legacy `Thread.stop()` fallback)
* `curl`, `tar`

### Commands Verified in This Session

```bash
# 1. Clone this repository
git clone https://github.com/Orionpluxary/BoundedJVM-Py.git
cd BoundedJVM-Py

# 2. Option A: Install pre-built / build and install to /opt/bounded-jvm-py -> /usr/local/bin/bounded-jython
bash scripts/install.sh

# 3. Verify CLI usage flags
bounded-jython --help

# 4. Run the full 5-scenario JVM integration test suite (normal run, 150ms loop timeout, strict policy guard, --repeat 5 JSON telemetry)
bash tests/run_tests.sh

# 5. Run offline syntax & policy verification tests on any Python 3.11+ host
python3 -m unittest tests/test_offline_checks.py -v
```

---

## Example Output

Observed in WSL2 Ubuntu (`openjdk version "17.0.21.1"`, Jython `2.7.4` via `/usr/local/bin/bounded-jython`):

```text
$ bash tests/run_tests.sh
==========================================================================
          BOUNDEDJVM-PY (FLAVOR #6) VERIFICATION TEST SUITE               
==========================================================================
CLI binary: /usr/local/bin/bounded-jython
Java info:  openjdk version "17.0.21.1" 2026-11-17

>>> TEST 1: Normal Script Run within 2000ms Bound (examples/demo_bounded_jvm.py)
[JVM-Python] Running inside Java Virtual Machine Host
[JVM-Python] Python Version: 2.7.4 (tags/v2.7.4:3f256f4a7, Aug 18 2024, 10:30:53) [OpenJDK 64-Bit Server VM (Ubuntu)]
[JVM-Python] System Platform: java17.0.21.1
[JVM-Python] Computed 95 primes up to 500 in 30.00 ms
[JVM-Python] Sample primes: [2, 3, 5, 7, 11] ... [467, 479, 487, 491, 499]
[JVM-Python] Script execution finished successfully.

=================== HOST TELEMETRY & BOUND COUNTERS ===================
  runs_executed       : 1
  bounds_tripped      : 0
  last_run_elapsed_ms : 969 ms
  total_elapsed_ms    : 969 ms
  avg_elapsed_ms      : 969.00 ms
  last_exit_status    : SUCCESS
=======================================================================
PASS [TEST 1]: exit code 0

>>> TEST 2: Basic Normal Script (tests/test_normal.py)
Normal script executed successfully. sys.platform=java17.0.21.1
...
PASS [TEST 2]: exit code 0

>>> TEST 3: Runaway Infinite Loop under 150ms Bound (tests/test_runaway.py)
Starting runaway infinite spin loop...

[HOST NOTICE] Status: TIMEOUT | Execution deadline exceeded: host bound of 150 ms tripped (elapsed: 213 ms)
...
  last_exit_status    : TIMEOUT
=======================================================================
PASS [TEST 3]: exit code 124

>>> TEST 4: Host Policy Guard under --strict-host (tests/test_policy_violation.py)
Host policy guard violation: disallowed system operation pattern detected -> 'import os'[HOST NOTICE] Status: POLICY_VIOLATION | Host policy guard violation: disallowed system operation pattern detected -> 'import os'
...
  last_exit_status    : POLICY_VIOLATION
=======================================================================
PASS [TEST 4]: exit code 2

>>> TEST 5: Repeated Host Invocations with JSON Telemetry (--repeat 5)
--- [Run 1 of 5] ---
Embedded iteration result: sum=49995000
...
--- [Run 5 of 5] ---
Embedded iteration result: sum=49995000

{"runs_executed": 5, "bounds_tripped": 0, "last_elapsed_ms": 19, "total_elapsed_ms": 166, "avg_elapsed_ms": 33.20, "last_status": "SUCCESS"}
PASS [TEST 5]: exit code 0

==========================================================================
                      ALL 5 TEST SCENARIOS PASSED                          
==========================================================================

$ python3 -m unittest tests/test_offline_checks.py -v
test_all_python_scripts_parse_cleanly ... ok
test_host_policy_guard_contains_hardened_patterns ... ok
test_run_tests_script_asserts_exit_codes ... ok
----------------------------------------------------------------------
Ran 3 tests in 0.241s

OK
```

---

## How It Works

* `BoundedPyHost.java`: Pre-screens scripts, creates a `PythonInterpreter` with UTF-8 I/O (`AutoCloseable`), runs execution on a worker thread, schedules a `ScheduledExecutorService` timeout task calling `worker.interrupt()` + legacy `Thread.stop()` fallback, and exits `0` (`SUCCESS`), `124` (`TIMEOUT`), `2` (`POLICY_VIOLATION`), or `1` (`RUNTIME_ERROR`).
* `HostPolicyGuard.java`: Regex-based pre-execution scanner rejecting blocked imports (`os`, `subprocess`, `socket`), reflection/dynamic execution (`eval`, `exec`, `__import__`, `getattr`), `java.lang.Runtime`/`ProcessBuilder`, and optional file I/O when `--allow-io` is off.
* `HostTelemetry.java` & `ExecutionResult.java`: Thread-safe `AtomicLong` counters (`runs_executed`, `bounds_tripped`, `total_elapsed_ms`, `avg_elapsed_ms`) and `--telemetry-json` output.

```mermaid
flowchart TD
    A["bounded-jython script.py --max-ms N"] --> B["HostPolicyGuard (--strict-host)"]
    B -- Violation --> C["Exit 2: POLICY_VIOLATION"]
    B -- Pass --> D["Worker Thread (Jython 2.7.4) + Watchdog"]
    D -- Deadline Exceeded --> E["Interrupt/Stop Worker -> Exit 124 (TIMEOUT)"]
    D -- Finished --> F["Update HostTelemetry -> Exit 0 (SUCCESS)"]
```

---

## Limitations

* **Python 2.7 syntax only:** Embeds Jython `2.7.4`; Python 3-only syntax/libraries are unsupported.
* **JDK 20+ `Thread.stop()` removal:** On Java 20+, `Thread.stop()` throws `UnsupportedOperationException`, so uninterruptible CPU spin loops cannot be forcefully terminated by the legacy fallback once `worker.interrupt()` fires.
* **Regex pre-screen vs. full sandbox:** `HostPolicyGuard` screens script text via regular expressions; regex checks are defense-in-depth only and not a replacement for OS containers/process isolation for hostile code.
* **Shared `PySystemState` on `--repeat`:** Repeated invocations inside one JVM reuse `sharedSysState`, so global state mutations (`sys.modules`, `sys.path`) persist across `--repeat` runs.
* **Pre-built runtime binary:** WSL runtime checks above executed against the installed `/usr/local/bin/bounded-jython` built in `/opt/bounded-jvm-py`.

---

## License

Licensed under the Apache License, Version 2.0 (see [`LICENSE`](LICENSE)).

---

## Credits

* **Embedded Jython Runtime:** Uses `org.python:jython-standalone:2.7.4` from [jython/jython](https://github.com/jython/jython), licensed under the [Python Software Foundation License v2 (`LICENSE.txt`)](https://github.com/jython/jython/blob/master/LICENSE.txt).
