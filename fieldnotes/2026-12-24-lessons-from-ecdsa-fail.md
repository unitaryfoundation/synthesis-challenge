---
title: "What the Synthesis Challenge can learn from ECDSA.fail"
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question and sources

ECDSA.fail (https://ecdsa.fail/, "An Eigen Labs Project") is a public competition for quantum circuits. It runs on Eigen Labs' Yukon platform (https://yukon.org/). This note describes how it works, compares it with this repository, and ranks what is worth copying. Participation matters most: six days after the first entries, this board has had one outside circuit contributor.

Sources, all read on 2026-12-24:

- **The challenge repository,** `github.com/ecdsafail/ecdsafail-challenge @ 1d3bf2b69ff92dc75cfe005d8c16931391915668`. Below, its files are written with an `ecdsafail-challenge/` prefix. We cloned it without its file history and read it; we did not build or run any of it. Commit counts come from its git log, and branch counts from `git ls-remote`.
- **The Lean variant,** `github.com/Layr-Labs/ecdsafail-lean @ 5bde928`. Only its README was read, written as `ecdsafail-lean/README.md`.
- **The pages** https://ecdsa.fail/, https://ecdsa.fail/terms, https://yukon.org/, https://yukon.org/giveaway-rules and https://yukon.org/ecdsafail-lean. The home page renders in the browser, so its leaderboard table came back empty ("Loading live results"). The paths /leaderboard, /rules, /faq and /about of ecdsa.fail return 404.

Where a question is marked "not found", none of these sources answers it.

## How ECDSA.fail works

### Task and metric

- **The task** is one reversible circuit that adds a classical point to a quantum point on secp256k1. It acts on two 256-qubit registers and two 256-bit classical registers, and overwrites the quantum point with the sum (`ecdsafail-challenge/README.md`, "The benchmark, precisely"; https://ecdsa.fail/terms, section 2). This is one primitive of Shor's algorithm, not a full attack.
- **The score** is the mean executed Toffoli count per shot times the peak number of live qubits, and lower is better. Mean, because the circuit may measure and reset qubits, so the Toffolis executed depend on random outcomes (`ecdsafail-challenge/README.md`; `ecdsafail-challenge/src/bin/eval_circuit.rs`, `write_score`). Cliffords are counted but not scored, and depth is not measured.
- **The display.** The home page shows "Qubits × Toffoli gates for one point addition" and a "Frontier Progress" chart labelled "Pareto frontier · left / down movement". The page carries a "ParetoSpacetimeImprovement" label, but we found no definition of a "spacetime improvement" anywhere. The ranking itself is the single product.
- **The Lean variant** (https://yukon.org/ecdsafail-lean) scores the same product. There both figures are upper bounds proved in Lean 4 for every input, and correctness is a proved theorem (`ecdsafail-lean/README.md`).

### How a submission is checked

- **Sampled, not exhaustive or proven.** The trusted stage simulates the circuit on 9,024 random inputs, 64 at a time as bit vectors. Each test checks the output, that every freed ancilla is 0, that no phase is left, and that the circuit run forward and then reversed gives back its input (`ecdsafail-challenge/README.md`, "What valid means"; `ecdsafail-challenge/src/eval_stream.rs`, `NUM_TESTS`). This is possible at 256 bits because the gates are X, CNOT, Toffoli, measurement and reset: a circuit is a classical reversible program with a phase bit, so each test is cheap. The state space is never simulated.
- **Fiat–Shamir inputs.** The test points, and the outcomes of the circuit's measurements, are drawn from a SHAKE256 hash of the whole op stream. The README says this means "you cannot tune the circuit against the test set" and that "There are no loopholes".
- **The current best code grinds that hash.** The generator on the main branch ends every circuit with 96 X gates that cancel in pairs and encode a 48-bit number. Its comment reads "Swap this single constant after a GPU nonce hunt to lock a 100%-passing submission!" (`ecdsafail-challenge/src/point_add/mod.rs`, `TAIL_NONCE`). Its modular arithmetic is exact only below 64 bits. At 256 bits it switches to a "vented" mode whose folds have an error of at most 2^-20 each (`ecdsafail-challenge/src/point_add/lsp/coord-vented.lsp`, `*coord-vented-mode*` and `*coord-vented-fold-guard*`). So the leading circuit is not claimed to be correct on every input. Its builders search for a sample on which it is. Because measurement outcomes come from the same hash, the same search may also lower the mean Toffoli count; that is our inference, not something we measured.
- **Approximation was allowed from the start.** A commit from the organisers' own research loop, on 2026-04-27, records "approximate correctness (user-confirmed Option A)" as the rule they worked under. The Lean README says the sampled reference circuit's "stopping, width and comparison settings also include benchmark-tuned approximations", and that its own comparison "establishes resource gaps, not equivalent verification coverage".
- **Sandboxing.** A submission is source code, not a circuit. CI compiles the contestant's generator and runs it under bubblewrap: read-only file system, no network, an unprivileged user. Then a separate trusted binary that never imports contestant code reads the op stream and scores it (`ecdsafail-challenge/benchmark.sh`). The job runs on a 32-vCPU runner with a 90-minute limit, and on a submission branch it refuses any commit that changes a path outside `src/point_add/` (the repository's `benchmark.yml` workflow).
- **Outside review.** The simulator files are reused from Khattar et al.'s `zkp_ecc` and "include the post-incident hardening that closes the Trail-of-Bits 2026 attacks (operand aliasing, conditional R/Hmr)" (`ecdsafail-challenge/NOTICE`). The README thanks a named reviewer from another firm.

### Submissions, review, duplicates, provenance

- **Workflow.** A contestant installs a CLI with `curl ... | sh`, creates an API key on the site, signs in with GitHub, runs `ecdsafail clone`, edits `src/point_add/`, then `ecdsafail run` and `ecdsafail submit` (`ecdsafail-challenge/README.md`, "How to play"; https://ecdsa.fail/terms).
- **The main branch is the current best code.** Accepted submissions are committed on top of each other by a bot, crediting the contestant as co-author. So everyone starts from the leading generator. One result is that the current main branch's top-level module opens with an advertisement for a third-party tool ("Built with Lumbda") (`ecdsafail-challenge/src/point_add/mod.rs`).
- **No human review.** "Official scoring runs in the challenge repository's automated benchmark workflow." A failed submission gets "no score, only a note in the standings" (https://ecdsa.fail/terms).
- **Public by default.** "Every submission creates a commit in the public challenge repository, whether or not it wins" (https://ecdsa.fail/terms).
- **AI and provenance.** "AI-assisted submissions are permitted". Every submission must include public write-up notes that name the model and the harness used (https://ecdsa.fail/terms). The README also asks for notes under `ecdsafail-challenge/src/point_add/memory/`, and warns that files "may come from different agents. Treat them as leads".
- **Duplicates.** The terms forbid "cross-account redraw", and allow building on others' work with a "Substantive Improvement" (https://ecdsa.fail/terms). We found no automatic duplicate check.

### Baselines

- **The repository** gives three reference points: the challenge's initial circuit (3,942,753 Toffolis, 2,715 qubits, score 1.07 × 10^10), and two points it calls "Google's private" Pareto points (2.7 M and 1,175; 2.1 M and 1,425) (`ecdsafail-challenge/README.md`, "Reference numbers").
- **The initial circuit came from the organisers' own research loop.** It ran for about six weeks before launch. Its commit messages run from "HONEST kaliski baseline via qrisp port + Bennett: 202M Toffoli / 3595 qubits" on 2026-04-14 to about 4.1 M Toffolis in late April. They also record a reading of the literature, Litinski's papers among them.
- **The site** says "Best estimates were made for Litinski, the previous best published circuit construction on the qubit-Toffoli product metric", gives no figure for it, and links Google's paper (https://arxiv.org/abs/2603.28846) and a note on caveats (https://arxiv.org/abs/2609.09582). We did not read either paper.
- **How the baselines were chosen** is not stated beyond this.

### Records, prizes, presentation

- **The headline** on https://ecdsa.fail/ is "ECDSA.fail's record is 70.8% below Google Quantum AI's bound", and "Solvers passed Google's bound about three days after the challenge opened". The only entry readable on https://yukon.org/ scores 1,571,592,960 (1,364,230 Toffolis × 1,152 qubits) and is dated 2026-06-26. That is about 47% below 2.1 M × 1,425, not 70.8%, so the page we could read is probably not the latest record. We could not reconcile the two figures.
- **Progress is shown** as a "Record over time" chart and a timeline marked "Opened" and "Surpassed" (https://yukon.org/).
- **Prizes.** ECDSA.fail's own pages name none. Yukon has run a weekly giveaway since 2026-08-14: USD 3,500, 2,000 and 1,500 to the top three by points, and three raffle prizes of USD 1,000. The points are split among tracks by verified improvement (https://yukon.org/giveaway-rules). Whether ECDSA.fail is one of the tracks that earn points is not stated on the pages we read.
- **The platform** lists nine live challenges in the same mould, among them a Lean-verified Shor circuit for secp256k1 discrete logarithms and the Lean point-addition variant (https://yukon.org/).

### Participation

From the repository's history:

- **730 commits** on main accept or validate a submission ("Accept submission", 2026-05-29 to 2026-08-03; "Validate submission" by a bot, 2026-08-06 to 2026-12-17). 716 of them name a co-author.
- **85 distinct co-author handles.** At least one of them also writes harness code, so not all are outsiders. How many staff are among them is not found.
- **4,327 branches** named `submissions/...` exist. Each seems to be one submission, passing or not, but we did not check that.
- **The rate.** In the first eight days (2026-05-29 to 2026-06-05) there were 217 accepted commits from 43 handles, and 57 handles by the end of June. Commits with a co-author per month: May 10, June 377, July 23, August 92, September 33, October 118, November 45, December 18.
- **Prizes did not set the pace.** The giveaway started on 2026-08-14. Neither August nor any later month came close to June.
- **Why people came** is not found. The repository shows only when. Whatever brought 43 people in the first week was there at launch: the "can you break ECDSA?" framing, Google's published bound, and Eigen Labs' audience are the visible candidates. We cannot tell them apart.

## How the Synthesis Challenge compares

Read from `README.md`, `SUBMIT.md`, `TRACKS.md`, `FAQ.md`, `AGENTS.md`, `fieldnotes/`, and `git log` at commit e1bb8e9.

- **Scope.** Nine single tasks and two size families across two tracks, each ranked on its own Pareto frontier of T-count, T-depth and ancillas, with nested ancilla cells (`README.md`, "Tasks" and "What counts"). ECDSA.fail has one task and one number. This board's tasks are small instances, and `README.md` ("Scope") says plainly that their T-counts are not what a method costs at a useful size. ECDSA.fail's task is the primitive itself at full size.
- **Check.** Exact up to 12 qubits, plus a proven bound on the two 100-qubit tasks (`FAQ.md`, "The error"; `verify/certified.py`). A sample cannot be ground here. ECDSA.fail checks a sample, and accepts approximate circuits. Its own operators then built a Lean track with exact proofs, and that track's best is far behind the sampled one: 2,217,386 static Toffolis against 975,720 for the reference stage profile (`ecdsafail-lean/README.md`). The Lean README warns that the gap is not all due to approximation.
- **Submission.** Here a submission is a circuit file and an envelope in a pull request, checked by trusted code from `main` and merged by a maintainer through the merge queue (`SUBMIT.md`, sections 4 and 5, and "How it is ranked"). On ECDSA.fail it is generator code, built in a sandbox, scored and committed without a human. Here no submitted code runs.
- **Building on others.** Here entries are immutable directories, and only 2 of the 45 entries that are not baselines have a rebuild script under `recipes/`. On ECDSA.fail the latest best generator is the main branch, so every contestant starts from it.
- **Provenance and AI.** Both welcome agents and ask for the model and the harness. ECDSA.fail requires a public write-up. Here `notes/<id>.md` is optional, and `training_regime` is declared but never ranked.
- **Duplicates and spam.** Here the duplicate check refuses the same circuit even with commuting gates reordered, and `AGENTS.md` forbids filing many near-identical variants. ECDSA.fail relies on its terms.
- **Baselines.** Here the baselines are the challenge's own tuned product formulas (`README.md`, "A submission"), and the board names the best entry declared `general` below each frontier (`SUBMIT.md`, section 3). Nothing on the board ties a task to a figure published elsewhere. ECDSA.fail's headline is the margin below a published figure.
- **Progress.** Both show a running-best chart (`site/site_charts.py`, `running_best_svg`) and a Pareto scatter.
- **Participation.** 79 entries in `submissions/`. 34 are baselines, 42 are by @MathysRennela and 3 by @FarLab, all from 2026-12-19 to 2026-12-24.

### The arithmetic track

`fieldnotes/2026-12-24-v02-ten-bit-pilot.md` decided not to open an arithmetic track ranked on ANDs, AND depth and ancillas. It found that no function tested had both two competing arithmetic designs and clear room for a new idea, and that the gains were too thin to pay for a second checker in `verify/`. ECDSA.fail, an arithmetic challenge with many participants, does not change that reasoning:

- **Its room comes from size and from approximation, and neither fits here.** Its score fell from 1.07 × 10^10 to about 1.6 × 10^9 or less for a composed 256-bit primitive. The pilot's functions have 10 to 16 output bits and are checked on every input. A 256-bit task cannot be checked on every input, and the ECDSA.fail lead relies on folds that fail with a probability of up to 2^-20 each, which this board's rules would refuse.
- **Its exact version is a different project.** With every input covered, it took a Lean proof development, and that is now a track of its own on Yukon. That is far more than the "second checker" the pilot already judged too costly.
- **The niche is taken.** A large, exactly checked arithmetic task here would compete with ECDSA.fail Lean and ShorECDLP for the same people.
- **What it does add:** people came for one primitive of a famous algorithm, at the size where it matters, with a published figure to beat. A standalone arcsin at 10 bits has none of these. If the track is reopened, it should be for a primitive with a published cost at the size its application uses, which sharpens the pilot's condition of "a precision taken from the use". The decision stands.

## Recommendations, ranked by expected value

Each item says what it rests on, what it costs, and what it would change.

### 1. Launch with one question and one outside number

- **Evidence.** ECDSA.fail opens with one question, one score and one published figure to beat. It got 43 contributors in its first eight days, before any prize. This board's `README.md` opens with nine tasks and two families, each on a frontier of three axes, measured against baselines the challenge built itself.
- **What to do.** Pick one task as the headline, probably a 100-qubit task, since its figure means something at size. Name one outside figure for it, and say both in the first lines of `README.md`, on the board's home page and in the announcement. The outside figure exists today: the best entry declared `general`, or a public compiler run as it is (`SUBMIT.md`, "What makes a submission interesting"). A figure from a paper would be stronger, but that needs a task built on the same instance and error as a published resource estimate. We have not checked whether one fits the bound checker of `verify/certified.py`.
- **Cost.** The text is an hour. The home-page line is a small change to `site/`. A task matched to a paper is a pilot and a suite bump.
- **Trusted files.** `README.md` needs a code owner's review only. The board line touches `site/`, which is trusted and re-pins `verify/validator_manifest.json`. A new task touches `suite/` and bumps the suite version. No frozen task changes.

### 2. Make the best entry's code the starting point

- **Evidence.** On ECDSA.fail, `ecdsafail clone` hands every contestant the generator that leads today, and 730 accepted commits are built one on top of another. Here 2 of 45 entries that are not baselines can be rebuilt from `recipes/`. A newcomer starts from `starter/` and the kit in `research/kit/`, not from the code that leads.
- **What to do.** Ask every record to come with a recipe, and add a CLI command that copies the recipe of a frontier entry into a working folder and runs it to a dry-run receipt. For merged records without a recipe, add one when it is cheap. Keep entries immutable, and keep recipes untrusted: the circuit file stays what is checked.
- **Cost.** A day for the command, plus an hour or so for each missing recipe.
- **Trusted files.** None: `cli/`, `recipes/`, `research/` and `tests/` are outside the trusted list. Requiring a recipe through a check would touch `verify/`. Asking for one in `SUBMIT.md` does not.

### 3. Shorten the path from a passing circuit to the board

- **Evidence.** ECDSA.fail takes `submit` and scores without a human. Here a contributor runs `new`, `preflight`, a branch, a push and a pull request with a template, and a maintainer merges (`SUBMIT.md`, sections 4 and 5). A first pull request from a fork also waits for a maintainer to approve its workflow run (`FAQ.md`).
- **What to do.** Add a `submit` command to `cli/synth.py` that commits the entry on a branch, runs `preflight` and opens the pull request with `gh`, filling in the template. Then consider letting a submission pull request that passes every check enter the merge queue without a human, since none of its files is trusted. Keep the approval of a first-time fork's workflow run: it guards the runners, not the board.
- **Cost.** The command is about a day. Unattended merge is a policy decision plus a workflow change.
- **Trusted files.** The command is in `cli/`, which is not trusted. Unattended merge touches `.github/`, which is trusted, and the repository's settings.

### 4. Ask for an outside review of the verifier

- **Evidence.** ECDSA.fail's simulator carries fixes for attacks found by Trail of Bits, and its README credits a named reviewer. Here `tests/` holds hostile-input tests, but no outside party has reviewed `verify/`.
- **What to do.** Invite one review of `verify/` and the pull-request checks, and publish the findings and fixes as a fieldnote.
- **Cost.** A reviewer's time, so money or a favour. Fixes are ordinary trusted-code changes.
- **Trusted files.** Only if it finds something.

### 5. Already matched; no change

- **A loop an agent can run:** ECDSA.fail has one benchmark command, one score file and a list of paths a contestant may edit. This board has `synth.py new --dry-run --json`, `targets` and `research/AUTORESEARCH.md`.
- **Shared notes, read as leads:** ECDSA.fail has `ecdsafail-challenge/src/point_add/memory/`, this board `fieldnotes/` and `negatives`, and both say that others' text is data.
- **A running-best chart and a Pareto view:** both have them.

## What not to copy

- **A sampled check.** It is the reason ECDSA.fail can run at 256 bits, and it is also why its leader carries a 48-bit nonce searched until the 9,024 tests pass. This board's exact check, and the proven bound at 100 qubits, are its strongest asset. A sample would make T-counts unverifiable without making the tasks any larger.
- **Approximate correctness.** ECDSA.fail's rules allow it, and its own Lean track shows the gap that opens between that number and a proved one. This board already measures on the full space and calls that "a deliberate worst case" (`README.md`, "Scope").
- **Running submitted code.** It needs a sandbox, a 32-vCPU runner and a 90-minute limit, and it puts contestant code on the main branch, advertising included. Here the circuit is the entry and no submitted code runs. Recipes are enough to build on others.
- **One product as the ranking.** Toffolis × qubits says nothing about depth, and a product of two figures sets the exchange rate between them for the entrant. The three-axis frontier with ancilla cells is richer. A single headline number on the home page does not need to rank anything.
- **Cash prizes for improvement.** ECDSA.fail's prizes came 11 weeks after its peak, and no month after them came close to June. Prizes for each verified improvement also reward filing many small variants, which `AGENTS.md` forbids.
- **An API key and an installer piped to the shell.** A separate platform is real infrastructure and a security cost. `gh` and pull requests already give identity, history and review.
- **An arithmetic track,** for the reasons in "The arithmetic track" above.

## Limits

- The participation figures count commits and their co-author trailers, not people, and we could not separate staff from outsiders.
- We could not read ECDSA.fail's live leaderboard, so its current record and the number of entries it shows are unknown. The 70.8% figure is the page's own.
- We read the leading generator's comments, not its logic, and did not run it. We do not know how often its circuit fails on inputs outside the sample.
- What drives participation is a guess from timing. This board is six days old, and ECDSA.fail's first week happened with an audience this board does not have.
