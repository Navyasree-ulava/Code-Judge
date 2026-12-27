# Code Judge

[![Tests](https://github.com/Navyasree-ulava/Code-Judge/actions/workflows/tests.yml/badge.svg)](https://github.com/Navyasree-ulava/Code-Judge/actions/workflows/tests.yml)

A website for solving programming problems, like LeetCode. You write Python or C++ in the browser, try it on the examples, submit it, and see how many hidden tests it passes.

The hard part is what happens after you click Submit. The server has to run code written by strangers, so every program runs in its own locked-down Docker container, and a queue spreads the work over as many workers as you start.

![Solving a problem](docs/run.png)

**[Watch the demo video](docs/demo.webm)** (under three minutes, no sound)

## How it works

```mermaid
flowchart LR
    Browser -->|submit code| API[API<br>FastAPI]
    API -->|1. save submission| DB[(PostgreSQL)]
    API -->|2. queue its ID| Queue[(Redis Streams)]
    Queue -->|3. take next ID| Worker[Workers]
    Worker <-->|4. read code and tests<br>6. save verdict| DB
    Worker -->|5. run each test| Sandbox[Docker container<br>no network, read only]
    Browser -.->|ask until done| API
```

1. The API saves the submission in PostgreSQL and puts only its ID in the queue. It never runs any code itself.
2. A worker takes the ID, compiles C++ in a sandbox, and runs the program once per test in a new container. The expected output stays outside, and the worker compares it.
3. It stops at the first failed test and saves the verdict and score.

### When something breaks

| Problem | What happens |
| --- | --- |
| A worker dies while judging | Its heartbeat stops. After 30 seconds another worker takes the submission over, because a message is only removed from the queue after its verdict is saved. |
| Redis is down or loses its data | Submissions are still saved. A worker regularly looks for forgotten ones and queues them again. |
| The same submission is judged twice | Only the first verdict is stored. |
| Docker fails | The submission is tried up to three times, then marked System Error, which never counts against the user. |

## Measured speed

Measured on 27 December 2026 on one GitHub Actions machine (4 virtual CPUs, 16 GB memory, Linux) that also ran the database, the queue, the API and the test itself.

| Workers | Submissions per minute | Median time to verdict | p95 time to verdict | Submissions measured |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 53 | 9.1 s | 9.7 s | 160 |
| 2 | 95 | 5.0 s | 5.5 s | 285 |
| 4 | 130 | 3.6 s | 4.0 s | 390 |

Eight simulated users each submitted a correct solution, waited for the verdict and submitted again, so these times include waiting in the queue. Three in four submissions were Python, across all 16 problems, and one in four was C++. Each row combines two rounds of 90 seconds. See [measure_load.py](tests/measure_load.py) for the method.

Two workers were 1.8 times as fast as one, but four were only 2.5 times as fast. All parts shared the same 4 CPUs, so workers on machines of their own are the next thing to try.

## Security

Every submission is treated as hostile. Each container has:

- no network, a read-only file system, and a small `/tmp` that cannot run programs
- an unprivileged user, no Linux capabilities, and no way to gain privileges
- limits on CPU time, clock time, memory, processes and output
- only the submitted file inside it, never the expected answers, project files, secrets or the Docker socket

Compiling C++ is untrusted too, so it happens under the same rules. [Automated attacks](tests/test_attacks.py) such as fork bombs, memory hogs, endless output and [compiler bombs](tests/test_cpp.py) run on every push.

Passwords are hashed with Argon2id. Logins, example runs and submissions are rate limited. Users can only read their own submissions, and error output is shown only for the public examples, since a program could print a hidden test there.

**Known limits.** Docker containers share the host's kernel, so a kernel bug could let a program escape. Before opening this to the public:

- run the containers with [gVisor](https://gvisor.dev), which puts another layer between programs and the kernel
- run workers on a separate machine that holds nothing else, because access to Docker is as powerful as being root
- give workers a database user that can only read problems and update submissions
- serve the site over HTTPS, and change the development passwords in `docker-compose.yml`

## Run it yourself

You need Docker, Python 3.11 or newer, and Node.js 24.

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
docker pull python:3.12-slim
npm --prefix web ci
.venv\Scripts\python dev.py
```

On Linux and macOS, use `.venv/bin/` instead of `.venv\Scripts\`. Then open http://127.0.0.1:5173. To judge more submissions at once, start more workers with `python -m worker.main`.

To run the tests while the database and queue are up:

```
python -m pytest
npm --prefix web run test:e2e
```

## Where things are

| Folder | Contents |
| --- | --- |
| `judge/` | the sandbox, compiling, comparing output, verdicts |
| `api/` | the FastAPI app, database tables, login |
| `worker/` | takes submissions from the queue and judges them |
| `web/` | the React and TypeScript website |
| `problems/` | 16 problems with statements, tests and solutions |
| `tests/` | automated tests, attacks and the load test |

To add a problem, copy a folder in `problems/` and run `python -m api.seed`. To add a language, add an entry to `languages.py`.
