# workbench-io: agent instructions

An open-hardware instrument design for I2C, SPI, SWD, JTAG, logic-level UART and slow analog output.
No board has been built or tested. Read [README.md](README.md), [docs/concept.md](docs/concept.md)
and the [program table](docs/protocols.md) for design and simulation limits.

- **This repo is public.** Everything here, issues and history included, can be read by anyone. Put no costs, margins,
  supplier conversations or unannounced ideas here. A new idea for the product that is not already in `docs/` needs
  Robb's approval before it is written here.
- **Do not claim a feature works before it has been built and tested.** Say whether a result is a calculation, a
  simulation, an FPGA test or a hardware test.
- **Ordering boards or parts needs Robb's approval.** So does contacting a supplier.
- **The safety rules in `docs/concept.md` are requirements.** Do not relax one to make a design pass.
- **The emulator is a separate repo.** Record the exact commit used. Changes to its design or firmware go through issues
  in [`sg13cmos5l-protocol-emulator`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator). Nothing here may delay or
  change its contest entry, due 2027-01-18.
- **Cite a datasheet for every electrical limit you rely on**, with its revision and page. A search extract is not enough.
- **Use KiCad with [`kicad-tools`](https://github.com/2AMLogic/kicad-tools) (`kct`).** When the tool is missing something
  or awkward, file a generic issue there.

<!-- BEGIN LOOM ORCHESTRATION -->
This repository uses [Loom](https://github.com/2AMLogic/loom) for AI-powered development orchestration — see the Loom repository for the full guide (roles, labels, worktrees, configuration). When installed, Loom also writes a locally-substituted copy of that guide to `.loom/CLAUDE.md`.

Work is coordinated through `loom:` labels on issues and pull requests, and the same roles run either under `loom-daemon` or by hand in an attended session — daemon mode is optional. Create the labels once with `.loom/scripts/sync-labels.sh` (an install ships `.github/labels.yml` but does not create the labels on the forge). A pull request ready for review carries `loom:review-requested`; Judge reviews it and applies `loom:pr` (approved) or `loom:changes-requested`; Doctor fixes a `loom:changes-requested` pull request and returns it to `loom:review-requested`. Only a `loom:pr` pull request gets merged, and always via this repo's merge script (`.loom/scripts/merge-pr.sh`) — never a raw forge merge command such as `gh pr merge`. Full state machine: `.loom/docs/label-state-machine.md`.
<!-- END LOOM ORCHESTRATION -->

<!-- BEGIN REPO-SKILLS -->
This repository has [Repo Skills](https://github.com/2AMLogic/repo) v0.31.4 installed —
general repository hygiene and environment commands invoked as `/repo:<command>`. Run
`/repo:help` for the command list, or see `.claude/skills/repo/SKILL.md` for the full
guide. Hygiene commands apply safe, reversible fixes by default and report each
change; run with `--ask` to review first, and `--prune` to allow irreversible
removals. Managed by `install.sh` — edit outside the markers only.
<!-- END REPO-SKILLS -->
