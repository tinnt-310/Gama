# GAMA publication

Repository: https://github.com/tinnt-310/Gama (public, explicitly authorized).
Branches: `main` (official, manual integration), `linux` (machine-1), `windows` (machine-2).
The publisher derives its branch from the OS and rejects a mismatched Machine ID.

On this Linux machine, run `pushgama`, `statusgama`, or `pullgama` from any directory.
The persistent commands are installed in `~/.local/bin`; Bash PATH is installed in
`~/.bashrc` and the existing login profile already includes this directory.
Configuration: `ops/gama-sync/config.json`. State, publication Git repository,
worktree, locks, receipts, and backups: `outputs/gama_sync/production/` (excluded from Git).
Installation updates only Git metadata in the main GAMA input checkout: its existing
local branch tracks `origin/linux`, and a pre-push guard rejects other Gama branches,
deletions and non-fast-forward updates. The checked-out branch, source files and
index are preserved. Frozen Collect repositories keep their original Git metadata.
Root `README.md`, `README_GAMA.md`, and `README_LENH.md` use the Linux-specific
templates in `ops/gama-sync/linux/`, configured through `documentation_overlays`.
Every publication reapplies these templates after reading source, so automatic
pushes keep the Linux instructions. Original source documents and frozen snapshots
remain unchanged; template hashes are recorded in `docs/publication/identity.json`.

`pushgama` reads dirty and untracked GAMA source without changing its branch,
index, worktree or running supervisor. It includes the main GAMA project,
original and recovery Collect source snapshots, Native Kernel assets, reports,
configuration and source hashes. It commits in the dedicated publication worktree,
pushes only the OS branch, and verifies the advertised SHA, GitHub API commit and
fetched Git tree. A pre-push hook also rejects other branches and deletions.
Repeated identical publication creates no commit. `pushgama --check` prepares a
local commit and dry-runs the push; it never uploads or changes remote refs.

Remote changes cause publication to stop. `pullgama` rejects a running GAMA or
Collect process and downloads the OS branch using fast-forward only into the
publication worktree. Incoming files remain there for review before applying to
the live project; this command never overwrites dirty simulation source.
Subsequent publication refuses to overwrite incoming remote changes until those
exact changes have been reconciled into the source inputs.
`statusgama` reports source edits, local/remote SHA, ahead/behind counts, and
eligible datasets that lack local upload receipts. Local upload receipts are
only a cache: every manual push checks actual Releases to avoid duplicates and
verify existing uploads. The next manual push detects lost/missing remote assets.

The independent `gama-publish.timer` runs every two minutes and only publishes
when a newly verified Collect dataset is found. It runs Python directly, uses
no LLM or Antigravity, and does not restart or modify any simulation supervisor.
It resumes after login/reboot. `systemctl --user status gama-publish.timer` and
`journalctl --user -u gama-publish.service` show its status. User lingering can be
enabled when publication must also run while the user is logged out. On this
machine `Linger=yes` was verified, so the user timer can run without a login session.

Dataset requirements: native session manifest has terminal `complete`, `VERIFIED`
or `SEALED` status, `dataset_verified`, protocol eligibility and native verification;
matching source/configuration identities, physical, day, payload, gateway,
collection and measurement validations; matching completion time and Run ID;
all artifact hashes match; no negative communication byte counter; no credentials,
symlinks or writable open file descriptors; files unchanged for at least 120s.
Unrecognized sealing schemas fail closed and appear in the blocked-dataset report.
Verification is dataset integrity, not scientific acceptance or training approval.

Release names include OS, Machine ID, charging mode, seed, Run ID and a content
identity hash. Data is gzip-compressed with normalized tar metadata and split into
parts of at most 1900 MiB. A draft Release is finalized only after verifying every
asset's size and SHA-256 through GitHub's asset digest (or a downloaded hash when
the API lacks a digest). Existing assets are never overwritten. Draft uploads can
resume, and content identities prevent duplicate dataset uploads after state loss.
Each Release has `dataset-manifest.json` and `SHA256SUMS`. To restore on Linux:
The part limit stays below [GitHub's 2 GiB per-asset limit](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).

```bash
gh release download RELEASE_TAG --repo tinnt-310/Gama
sha256sum -c SHA256SUMS
cat dataset.tar.gz.part* > dataset.tar.gz
# Verify dataset.tar.gz against archive_sha256 in dataset-manifest.json.
tar -xzf dataset.tar.gz
```

On Windows, clone the `linux` branch to obtain the installation tools, then run
`publication-tools/ops/gama-sync/Install-GamaSync.ps1 -ProjectDirectory 'C:\path\Gama'`
in PowerShell (Python 3.10+, Git and authenticated GitHub CLI required). This installs
PowerShell profile functions for all hosts, persistent command wrappers on the
user PATH (also usable when profile scripts are restricted), and an independent
scheduled task. The source Git metadata is configured for `origin/windows` when
its origin matches the Gama repository; files/index/checked-out branch are preserved.
The Windows adapter has to be validated on the Windows machine; Linux installation
does not imply Windows runtime acceptance. Neither operating system merges into main.

Secrets are checked by excluded credential paths and content signatures, including
zip/jar member contents. Keep credentials in GitHub CLI's credential store. Do not
add credentials to project files. Branch archival keeps original commit identities
under `archive/branches/...` tags, with a verified local Git bundle before old remote
branches are removed. Local developer/simulation branches are not renamed or deleted.
The one-time consolidation defaults to preparation only. Deletion requires an
explicit `--apply --receipt <approved-plan>` and skips any branch whose SHA changed
after that plan. The approved 19 branches were archived and removed on 2026-12-04;
GitHub was checked directly to contain only `main`, `linux`, and `windows`.
