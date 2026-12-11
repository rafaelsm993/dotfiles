# Bruno Collections Git Backup Implementation Plan

> **Execution:** Plan only. Get approval for the exact collections and remote owner before any upload. The user runs the commit; push only with explicit permission. Commands below are for execution, not commands already run.

**Goal:** Make the current Bruno collections restorable after reinstall from a dedicated Git repository without putting credentials or sensitive test data in Git.

**Architecture:** Bruno already stores collections as OpenCollection YAML, so version the native files in `/mnt/FILES/Projects/bruno-collections` and point Bruno at that checkout only after verifying a clean restore. Use a private, policy-approved remote for the collection files and an approved password manager or encrypted vault for the values needed to run them; do not treat the Bruno application profile as source code.

**Tech stack:** Bruno desktop, OpenCollection YAML, Git, GitHub CLI, PyYAML, Gitleaks. No custom backup service, CI, or changes to the existing collections' requests are needed.

## Current context and assumptions

- The live workspace is `/home/user/.config/bruno/default-workspace/workspace.yml` (not a symlink to the dotfiles repo). Read at 21:40–21:41 UTC on 2026-12-11: it lists `Intelipost` → `/home/user/Documents/bruno/Intelipost` and `Marketing Cloud - Curva ABC` → `/home/user/Documents/bruno/MarketingCloud-CurvaABC`. Neither source is in a Git worktree. The sample collection and `Intelipost.stub.bak` are not workspace entries and are out of scope.
- The observed Intelipost inventory is four request YAML files, `opencollection.yml`, and `environments/Staging.yml`. Curva ABC has twelve request YAML files, `opencollection.yml`, and `environments/HML.yml`. Contents and credentials were not inspected. Recheck the inventory when executing; do not silently add unrelated files.
- Dotfiles at `8937b57` currently points Bruno at the old Intelipost worktree in `bruno/.config/bruno/default-workspace/workspace.yml`; `scripts/projects.txt` provisions that worktree. Neither is the live collection source. Do not change dotfiles or the worktree in this backup task; document the explicit post-bootstrap restore below. A later integration can change the opt-in bootstrap once the owning organization and access model are settled.
- Proposed scope is both live collections, subject to authorization **per collection**. A private personal repository is not automatically an approved place for company integration definitions, internal endpoints, or customer examples. If no approved remote is available, make only the sanitized local repo, and report that no off-machine backup was made. If policy separates the collections, use separate approved repos or back up only the approved one.
- Commands use Bash (`bash` first if at a Fish prompt), on the host unless marked restore machine. Verification expectations below are acceptance criteria, not observed results. Host PyYAML 6.0.4 was found; `gitleaks` was not on PATH, but the package is in the configured package index.

## Task 1 — Establish scope and destination (2–5 min)

1. Confirm the two live paths still match the workspace and the destination is unused:

```bash
rg -n '^\s*(- )?(name|path):' "$HOME/.config/bruno/default-workspace/workspace.yml"
test ! -e /mnt/FILES/Projects/bruno-collections && test ! -L /mnt/FILES/Projects/bruno-collections
findmnt -M /mnt/FILES -no TARGET
```

   Expect the two names/paths above, successful `test`, and `/mnt/FILES` as the mount target. If the path exists, stop and inspect it; do not overwrite or initialize over it. If names/paths changed, use the live workspace and agree scope before proceeding.
2. Record approved collection names, approved remote owner, and whether internal endpoints/examples are permitted. Default repo name: `bruno-collections`. Never assume the personal GitHub account is the destination. Once the owner is approved, check `gh auth status` and `gh repo view "$OWNER/bruno-collections" --json nameWithOwner,visibility`; if a repo exists, stop and confirm ownership/history before using it. A permissions or network error is not proof of absence.

## Task 2 — Create the local snapshot (2–5 min)

Ask the user not to edit the collections during the copy. The block below is for **both approved**; for a one-collection backup, remove the unapproved name from the `for` list and use the single-collection expected count in Task 3. This copies only regular YAML files at the observed locations, not dotfiles, symlinks, application state or the old repo's history.

```bash
(
  set -euo pipefail
  repo=/mnt/FILES/Projects/bruno-collections
  test ! -e "$repo" && test ! -L "$repo"
  mkdir "$repo"
  git -C "$repo" init -b main
  for name in Intelipost MarketingCloud-CurvaABC; do
    src="$HOME/Documents/bruno/$name"
    test -f "$src/opencollection.yml" && test ! -L "$src/opencollection.yml"
    mkdir -p "$repo/$name/environments"
    find "$src" -maxdepth 1 -type f -name '*.yml' -exec cp -t "$repo/$name" -- {} +
    find "$src/environments" -maxdepth 1 -type f -name '*.yml' -exec cp -t "$repo/$name/environments" -- {} +
  done
)
```

Create `/mnt/FILES/Projects/bruno-collections/.gitignore` with exactly:

```gitignore
.env*
secrets.json
*.db
*.db-*
*.sqlite*
node_modules/
*.bak
```

Do not copy anything under `/home/user/.config/bruno` into the repo. The expected result is a new local Git checkout with untracked files and an unborn `main` branch; originals are untouched. If an intentional nested request folder or fixture is discovered, review that content separately and extend the copy/staging allowlist explicitly rather than copying the whole profile or tree.

## Task 3 — Review and validate the exact snapshot before committing (2–5 min per collection)

- Review the staged candidates locally, without echoing their contents to chat or execution logs. Check environment values, auth/header values, scripts, sample bodies, IDs and URL query strings. Replace credentials with references to existing Bruno secret variables or declare new ones with `value: ""` and `secret: true`; use sanitized fixtures or variables where internal data is not approved. Do not remove needed auth logic. Write variable **names only**, corresponding environment and setup order into `/mnt/FILES/Projects/bruno-collections/README.md` after reviewing them; include Task 5's clone/open steps. Keep values in the approved vault for restore. Do not copy `secrets.json` or assume it works after reinstall.
- Install Gitleaks if needed (`sudo pacman -S gitleaks`, user enters sudo). Stage the exact reviewed files. Below is the two-collection example; omit the two explicit groups belonging to a collection outside scope.

```bash
cd /mnt/FILES/Projects/bruno-collections
 git add -- .gitignore README.md Intelipost/*.yml Intelipost/environments/*.yml MarketingCloud-CurvaABC/*.yml MarketingCloud-CurvaABC/environments/*.yml
 git diff --cached --check
 git diff --cached --name-only
```

- Check exactly what would go into the commit, in a temporary export of the index. With both collections expect `Validated 20 YAML files`; Intelipost alone: 6; Curva ABC alone: 14. `git diff --cached --check` and Gitleaks must exit 0. A changed source inventory needs an explained count, not an ignored error. Re-stage and repeat after any edits. Gitleaks cannot detect all internal data; manual review is mandatory. Keep scanner output local and redacted.

```bash
(
  set -euo pipefail
  cd /mnt/FILES/Projects/bruno-collections
  staged=$(mktemp -d)
  trap 'rm -rf -- "$staged"' EXIT
  git checkout-index --all --prefix="$staged/"
  /usr/bin/python3 - "$staged" <<'PY'
from pathlib import Path
import sys
import yaml

root = Path(sys.argv[1])
files = sorted(root.rglob('*.yml'))
assert files, 'No staged YAML files'
for p in files:
    try:
        data = yaml.safe_load(p.read_text())
    except yaml.YAMLError:
        sys.exit(f'Invalid YAML: {p.relative_to(root)}')
    assert isinstance(data, dict), f'Expected YAML mapping: {p.relative_to(root)}'
    if p.name == 'opencollection.yml':
        assert 'opencollection' in data, f'Missing collection marker: {p.relative_to(root)}'
print(f'Validated {len(files)} YAML files')
PY
  gitleaks dir "$staged" --redact=100 --no-banner
  git check-ignore --no-index -q Intelipost/.env.local
  git check-ignore --no-index -q MarketingCloud-CurvaABC/secrets.json
)
```

  Commit checkpoint (user only, after the review and checks): `git -C /mnt/FILES/Projects/bruno-collections commit -m "Back up Bruno collections"`. `git -C /mnt/FILES/Projects/bruno-collections status --porcelain` must then be empty; review unexpected files rather than staging them blindly. This is a data/config snapshot, not a new code feature; the index checks and restore drill are the tests.

## Task 4 — Publish privately and verify the exact remote (2–5 min)

With explicit permission to create the remote, set `OWNER` to the exact approved owner by entering it at the prompt. The intended destination must not already exist. First create it empty and verify privacy before any push. If organizational policy calls for an existing approved private repo instead, stop and confirm its default branch/history; do not force-push or reuse it silently.

```bash
cd /mnt/FILES/Projects/bruno-collections
read -rp 'Approved GitHub owner: ' OWNER
: "${OWNER:?Approved owner required}"
gh repo create "$OWNER/bruno-collections" --private --source . --remote origin
gh repo view "$OWNER/bruno-collections" --json nameWithOwner,visibility,url
git remote get-url origin
```

Expect `visibility` = `PRIVATE`, the exact approved owner/name, and `origin` pointing to that same repo. **Stop if any check differs.** Only after explicit push permission, run:

```bash
git push -u origin main
git rev-parse HEAD
git ls-remote --exit-code origin refs/heads/main
```

Expect the same SHA locally and on `refs/heads/main`. Record the remote URL and SHA. An empty private repo or an unpushed local commit is not a published backup.

## Task 5 — Rehearse restore and then switch Bruno (2–5 min each)

1. Rehearse from a different checkout (prefer the VM after bootstrap, otherwise a temporary directory on this host). Use `gh auth login` and `gh auth setup-git` first if the restore account needs HTTPS and isn't already authenticated. With `OWNER` set to the approved owner:

```bash
restore=$(mktemp -d)
git clone --branch main "https://github.com/$OWNER/bruno-collections.git" "$restore/bruno-collections"
git -C "$restore/bruno-collections" rev-parse HEAD
git -C "$restore/bruno-collections" ls-files
```

   Expect the published SHA and the reviewed file list. In Bruno use **Open Collection** and choose each restored directory containing `opencollection.yml`, then verify request tree and environment selector: Intelipost 4 requests / `Staging`; Curva ABC 12 requests / `HML`, if both are approved and the inventory is unchanged. Use a throwaway workspace or the VM so the current workspace isn't disrupted. No live requests are required for backup validation; do not run the shipment create/cancel requests or the collection Runner as a smoke test. If checking credential restore later, the owner re-enters values from the vault and selects an approved read-only sandbox request separately.
2. After verification, confirm the user can recover every required secret from the approved vault before switching the live workspace. On this host open the corresponding `/mnt/FILES/Projects/bruno-collections/Intelipost` and `/mnt/FILES/Projects/bruno-collections/MarketingCloud-CurvaABC` directories in Bruno and remove the old entries **from the workspace only** using the UI (never delete files). Check the saved `workspace.yml` paths after normal app exit. Retain the old directories as rollback until the user decides otherwise. On a fresh install, after normal bootstrap and login, clone the same remote into `/mnt/FILES/Projects/bruno-collections` if that path doesn't already exist, open the restored collections via the UI, remove the stale worktree entry if present, and restore values from the vault. Do not overwrite a surviving checkout; check status and pull with `git pull --ff-only` if clean and desired.

## Risks, tradeoffs and handoff

- Git captures committed/pushed changes only. After editing in Bruno, review diffs, repeat the secret checks, and have the user commit/push; no background autosync. Do not make edits in the old paths after switching.
- Scope is collection definitions and non-secret setup, **not** app settings, runtime tokens, caches, cookies, encrypted app-local secrets, or a byte-for-byte copy of the profile. If a value has no independent vault copy, the restore is not fully runnable until it is recovered or reissued. An approved encrypted off-disk backup is an alternative if the work data cannot live on GitHub.
- If a secret is ever pushed, rotate/revoke it first and follow the owner's incident and history-cleanup policy; deletion in a new commit is not enough.
- If switching fails, reopen the untouched original path(s) in Bruno. If upload is blocked, stop at the validated local checkout; do not claim reinstall protection until an off-machine restore is verified.
- Report exact included collections, reviewed YAML counts, remote visibility and SHA (or no remote), restore result and whether secrets still need re-entry. Dotfiles bootstrap integration is intentionally separate.
