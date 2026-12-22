# Troubleshooting

Start with the built-in probe - it reports most of the issues below:

```bash
curl -fsSL https://raw.githubusercontent.com/truenas-community-sysexts/cli-tools/main/get.sh \
  | sudo bash -s -- --check
```

## `No release is approved for TrueNAS train <train> yet`

`get.sh` (and `install.sh` run without `--release`, or `uninstall.sh` piped to
bash) only uses a release that a hardware test approved for this box's TrueNAS
train: the train is the major version from 26 on (every 27.x, RCs included)
and major.minor before that (25.10). No release is approved for this train yet, so
it stopped rather than install something untested. The message lists the
newest releases still waiting and links the open hardware-test issues; each
issue title names its train. Testing one on this train and closing it as
completed approves that release here. To install a specific release anyway,
pin it (at your own risk):

```bash
curl -fsSL https://raw.githubusercontent.com/truenas-community-sysexts/cli-tools/main/get.sh \
  | sudo bash -s -- --release=<tag>
```

## A tool isn't on `PATH`

1. Is the sysext merged? `systemd-sysext list` should show `cli-tools`.
2. If not, re-merge: `sudo systemd-sysext refresh` (or reboot - the PREINIT
   script does this automatically).
3. Confirm the command is actually in the bundle:
   `cat /usr/lib/cli-tools/manifest.txt`. Tools that already ship with TrueNAS
   are intentionally not included.

## The tools disappear after a reboot

The PREINIT script re-activates the sysext on boot. If they're gone:

1. Run the `--check` probe above and look at the "PREINIT script registered"
   and "PREINIT completed successfully this boot" lines.
2. Inspect the boot log: `journalctl -b -t cli-tools-preinit`.
3. Confirm the persistent copy exists: `ls /mnt/*/.config/cli-tools/`.
4. If the registration is missing, re-run the `get.sh` one-liner above
   without `--check`.

## The tools disappear after a TrueNAS update

This is expected mid-update (`/usr` is reset) and the PREINIT script restores
them on the next boot. If they don't come back, re-run the `get.sh` one-liner
without `--check` - the persistent copy on the data pool is unaffected by
updates.

## `install.sh` can't pick a pool

With multiple data pools and no existing config, the installer needs to be told
where to persist:

```bash
curl -fsSL https://raw.githubusercontent.com/truenas-community-sysexts/cli-tools/main/get.sh \
  | sudo bash -s -- --pool=<your-pool>
```

The path must be `/mnt/<pool>/.config/cli-tools` (what the boot-time PREINIT
script scans). `--persist-path` enforces this shape.

## A bundled tool fails to start with a library error

The apt-sourced tools carry their own libraries under
`/usr/lib/cli-tools/lib` with an `rpath`, so this should not happen. If it
does, it usually means the tool was built against a glibc newer than the
host's. Check `debian.suite` in `tracked-versions.json` - it should be the
*oldest* Debian base among the TrueNAS versions you run. Verify with:

```bash
ldd /usr/bin/<tool>     # nothing should say "not found"
```

## A new build won't publish / `check-releases` fails to push

`check-releases.yml` pushes `tracked-versions.json` back to `main` and
dispatches the build with a short-lived token minted from the
`sysext-ci-automation-app` GitHub App (secrets `CI_APP_ID` and
`CI_APP_PRIVATE_KEY`). The app is on the branch ruleset's bypass list; the
default `GITHUB_TOKEN` is not. If the token step or the push fails, check that
both secrets are set and the app is still installed and on that bypass list.
See [build.md](build.md#automated-updates).

## An app is down after a reboot: `no such file or directory`

`sudo docker inspect <container> --format '{{.State.Error}}'` names a file under `/usr`, often
one of NVIDIA's. The container started while a boot script was merging a sysext, which takes the
files of all merged sysexts away for a moment. Start it again from the Apps UI or with
`sudo docker start <container>`.

Current releases make Docker wait for the boot scripts, for at most 60 seconds. Every installed
sysext from this org does this for all of them, so one up-to-date sysext is enough, as long as
its boot script runs before Docker starts. To see whether Docker waited on this boot:

```bash
systemctl show docker.service -p ExecStartPre   # names ix-preinit.service
```
