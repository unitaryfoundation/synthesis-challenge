---
title: "Inviting tool and method authors: the decision and a contact plan"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Decision

On 25 December 2026 the maintainer approved two changes to the rule "don't file a dominated circuit", from https://github.com/unitaryfoundation/synthesis-challenge/issues/266 and https://github.com/unitaryfoundation/synthesis-challenge/issues/267. Both are prose in `SUBMIT.md` and `AGENTS.md`. No check, schema or board section changes.

- **A tool's own configuration.** Beyond the one run as it is per compiler and task, a tool's developers may file one more `general` configuration per tool. It must be published independently of this board and cited by version, filed on every scored task the tool supports, and chosen without running it on these tasks. That last condition cannot be checked and rests on the filer's word. The handle that opens the pull request must be a public maintainer handle of the tool.
- **The first entry with a method tag.** One dominated entry per method tag per task may be filed when no entry on that task uses the tag yet, with a note and a recipe or pinned source. It is verified and listed with its receipt, and never a frontier point. Tags are self-declared, so a maintainer checks that the tag fits.

Issue 267 proposed a separate reference lane, with a flag, checks and its own board section. The maintainer chose the prose exception instead: no new lane.

## Who to invite

The list keeps to tools already on the board and tools the repository's fieldnotes name. It gives no contact address. Each invitation goes to the channel the tool's own repository or paper names for its developers.

| Tool | Where the repository names it | What it can still file |
|---|---|---|
| Qiskit | on the board, `fieldnotes/2026-12-22-public-compilers.md` | its own configuration, and a default run on a scored task that has none from it. Its default run is on the board for the five v0.1 scored tasks. |
| TKET (pytket) | on the board, `fieldnotes/2026-12-22-public-compilers.md` | its own configuration, and a default run on a scored task that has none from it. Its default run is on the board for the five v0.1 scored tasks and the Heisenberg family. |
| PyZX | on the board, `fieldnotes/2026-12-22-public-compilers.md` | its own configuration, and a default run on a scored task that has none from it. Its default run is on the board as for TKET. |
| Rustiq (a Qiskit plugin) | `fieldnotes/2026-12-22-public-compilers.md` | a default run and its own configuration |
| BQSKit, staq, Feynman | `fieldnotes/2026-12-24-entry-diversity.md`, "Other compilers" | a default run and its own configuration |
| TODD (arXiv:1712.01557), Tpar (arXiv:1303.2042) | `fieldnotes/2026-12-24-entry-diversity.md`, phase-polynomial optimisers | as above, where a public release exists |
| Quartz (arXiv:2204.09033), VOQC (arXiv:1912.02250) | `fieldnotes/2026-12-24-entry-diversity.md`, superoptimisers | as above, where a public release exists |
| Quarl (arXiv:2307.10120), AlphaTensor-Quantum (arXiv:2402.14396) | `fieldnotes/2026-12-24-entry-diversity.md`, learned compilers | as above, where a public release exists |

The fieldnotes do not say for every tool whether a public release can be pinned. Check that before writing.

The same fieldnote names the authors of methods that no entry uses: qDRIFT (Campbell, arXiv:1811.08017), randomised orderings (Childs, Ostrander and Su, arXiv:1805.08385) and partially randomised formulas (Ouyang, White and Campbell, arXiv:1910.06255; Hagan and Wiebe, arXiv:2206.06409). No entry uses the `randomized-product` tag yet, so the first one on each task now fits the first-with-a-tag exception. Invite these authors too.

## What each invitation holds

- the task list in `README.md` and the board;
- the agent prompt in `SUBMIT.md`, "Contribute with an AI agent";
- the open problems in `research/OPEN_PROBLEMS.md`;
- the exception that fits the recipient, quoted from `SUBMIT.md`, "What makes a submission interesting".

## Sending

Sending the invitations is the maintainer's own action. This note sends nothing and records no reply. Once they are out, the maintainer can add who was contacted, on what date, and who answered, which is what issue 266 asks for.

## What would make a retry worthwhile

- **Count the entries again** a few weeks after the invitations, as `fieldnotes/2026-12-24-entry-diversity.md` suggests: entries, authors and frontier points per account.
- **Revisit the reference lane of issue 267** if first-with-a-tag entries become hard to tell apart from ranked ones on the board.
