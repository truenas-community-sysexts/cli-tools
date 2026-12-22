# Changelog

All notable changes to this project are documented here. The format is loosely
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

Releases are versioned by build date and CI run (`v<YYYY.MM.DD>-r<run>`) rather
than a semantic version, because the artifact is a moving bundle of upstream
tools rather than a single versioned product. The exact tool versions in each
release are listed in that release's notes.

## [Unreleased]

### Changed
- **Releases are approved per TrueNAS train, and nothing unapproved is
  installed.** The new one-liner is `curl -fsSL .../main/get.sh | sudo bash`
  (uninstall: `... | sudo bash -s -- --uninstall`). It derives the train from
  the TrueNAS version (the major from 26 on, so every 27.x including RCs is
  `27`; major.minor before that, e.g. `25.10`), picks the newest release
  approved for that train, and runs that release's `install.sh` (or
  `uninstall.sh`) with the release's `cli-tools-lib.sh` (and `restore.sh`)
  beside it. Approved means the release notes carry
  `<!-- verified-train: <train> -->`, or it is a full release with no such
  marker (every release from before this change, so `v2026.08.21-r11` stays
  the release on both 25.10 and 27 until a newer one is approved). With
  nothing approved for the train it stops and links the open hardware tests.
  `--release=TAG` pins any release.
- **`install.sh` has a `--release=TAG` flag**, and without it (and without a
  local image) downloads `cli-tools.raw` and `cli-tools-lib.sh` from the
  newest release approved for the box's train instead of GitHub's Latest.
  `get.sh` passes `--release=<tag>`; for a release whose `install.sh` predates
  the flag (r11 and older) it downloads and checks that release's
  `cli-tools.raw` itself and hands it over as a local image.
- **`uninstall.sh` piped to bash** fetches `restore.sh` and
  `cli-tools-lib.sh` from the newest approved release instead of Latest, and a
  failed lib download now stops it.
- **One hardware-test issue per train.** `build.yml` opens an issue per train
  in `tracked-versions.json` (`hardware-test` for TrueNAS 25.10,
  `preview-hardware-test` for the TrueNAS 26 beta), each naming its train in
  the title and body, with test steps that install through `get.sh
  --release=<tag>`. Closing one as completed approves the release for that
  train only (`promote.yml` adds the marker); the first approval also turns
  the pre-release into a full release and appends the changelog. GitHub's
  "Latest" now follows the newest release approved for a stable train and is
  cosmetic. Issues from before this change (no train marker) promote exactly
  as before. Superseded: TrueNAS 27 replaced the 26 beta train (#25) and is
  now a stable train (#45), and Latest is the newest release signed off on
  any train (#33).
- **`build.yml` no longer has the `mark_latest` input** (and `check-releases.yml`
  no longer passes it). A full release without markers is approved for every
  train, so publishing one straight to Latest would reach every box untested.
  Every release now starts as a pre-release.
- `tracked-versions.json` lists the supported `trains`;
  `validate-tracked-versions.sh` checks them. Lint runs unit tests for the
  release selection, `get.sh`, `promote.yml` and the hardware-test issues.
- **TrueNAS 27 replaces the 26 beta train** (#25). TrueNAS 26 was renamed 27
  at its first RC, so a box on the RC derives train `27`. New releases open
  their preview hardware test for train 27 instead of 26.
- **GitHub's "Latest" is the newest release signed off on any train**, by
  run number (#33). Before, it only followed releases approved for a stable
  train, so a newer release signed off on the 27 RC stayed below an older
  Latest. Nothing selects by Latest.
- **TrueNAS 27 is a stable train** (#45), now that 27.0 has shipped. Its
  hardware test uses the `hardware-test` label.

### Added
- Initial scaffold of the `cli-tools` sysext.
- Build pipeline (`build.yml`) that assembles a `cli-tools.raw` sysext from a
  mix of upstream prebuilt static binaries (`btop`, `ncdu`, `yq`) and
  Debian-packaged tools (`iotop`, `iftop`, `nethogs`, `tree`, `mtr`, `nmap`),
  with apt tools made self-contained via private-lib + `rpath` bundling.
- Daily upstream-version check (`check-releases.yml`) that auto-bumps
  github-sourced tools and triggers an unverified build for hardware testing.
- `install.sh` / `uninstall.sh` / `restore.sh` with `--check` and `--dry-run`,
  data-pool persistence, and PREINIT registration via `midclt`.
- Lint workflow: shellcheck, actionlint, and tracked-versions schema validation.
- Docs: install, build, architecture, troubleshooting.

### Fixed
- **Docker waits for the boot scripts, for at most 60 seconds**
  (truenas-community-sysexts/.github#26). TrueNAS starts Docker while PREINIT
  scripts still run. Merging a sysext at boot takes the files of all merged
  sysexts away for a moment, and a container that starts just then can fail
  ("no such file or directory") and stay down. The PREINIT script now makes
  `docker.service` wait until all PREINIT scripts are done. After 60 seconds
  Docker starts regardless, so a stuck script cannot keep apps down.
- **The release picker stays well under sudo's argument limit.** TrueNAS
  24.10 to 25.10 turn on sudo's `log_subcmds`, and the sudo they ship kills
  any command with an argument of 4096 bytes or more (`sudo: argv[2]
  mismatch`). The picker in `get.sh`, `install.sh` and `uninstall.sh` went to
  `python3 -c` as one argument 12 bytes under that limit. It now runs as
  `python3 -` from a quoted heredoc and reads the release pages from the file
  named by `RELEASES_FILE`. A test holds every inline `-c` program in the
  scripts under 2048 bytes.
- **The "Open hardware tests" link covers both labels.** With nothing
  approved for its train, `get.sh`, `install.sh` and `uninstall.sh` picked
  the `preview-hardware-test` label when the TrueNAS version was a BETA or
  RC. A 27 RC box is on the stable 27 train, whose issues are labelled
  `hardware-test`, so the link showed nothing. It now lists open issues with
  either label.
- **`grep -q` no longer reads from a pipe under `pipefail`.** Checks that
  piped a command into `grep -q` (the merge check in `install.sh --check`
  and the PREINIT script, the PREINIT log and unmerge error checks in
  `install.sh`, and the unresolved-library check in the apt-tool bundler)
  could read a match as a failure. They now match in `awk` or give `grep` a
  here-string.
- **The daily check reads `main`'s tip** (#27), so a run queued behind
  another one sees that run's version bump instead of bumping and building
  the same versions again. It also retries the build dispatch on a GitHub
  server error (#31): the bump is already pushed, so no later run would
  dispatch it again.
