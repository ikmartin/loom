# Research in another application

A viewer serves one quilt. Configure the host application with the viewer’s origin for that quilt. Store the document path and label with an evaluation so its link works when the viewer’s address changes. A link opens the current version. Record the source revision separately when the evaluation depends on a historical version.

## Updating Loom

The host loads the viewer from the running Loom server. Ship the viewer build with its matching server and reload Research after updating them. An open frame keeps the JavaScript it loaded. The host depends on the URL fields below and version 1 of the readiness message. It imports no viewer code and uses no internal API routes. Keep these fields compatible when changing the reader. Coordinate any breaking change with the host before rollout.

## Open a destination

Build the link with `URLSearchParams` and give the frame a fresh address for each new destination. Omit `research` for the standalone link.

```ts
const url = new URL('/', loomOrigin);
url.searchParams.set('research', '1');
url.searchParams.set('document', 'research/math/strategy-selection/selection.tex');
url.searchParams.set('label', 'thm:paired');
```

Use a listed, quilt-relative path to a LaTeX document, PDF, Markdown or Org file. For LaTeX, the optional label names a theorem, section or other place in that document’s last good report. A missing label leaves the paper open with an explanation (P13). An invalid path or unsupported destination gives a notice. A link cannot launch an external application or a widget. Without a destination, Research starts with no tabs. Its column starts folded. Expanding it gives access to the file tree, Library and Review. Keep the frame mounted to preserve its tabs and scroll position while switching back to an evaluation.

## Trust one parent

By default no page can frame Loom. For local development or SSH forwarding with the same port at both ends, start the viewer on the machine holding the quilt.

```sh
loom serve /path/to/quilt --port 8930 --research-parent http://127.0.0.1:5173
```

Use `http://127.0.0.1:8930` for the viewer and the exact parent origin the browser uses. Forward only on loopback. Only the initial frame navigation to `/?research=1` accepts that parent. The host must allow the viewer in its frame policy. Research runs the viewer with its own origin and normal user controls, including comments, suggestions and Keep. Trust the parent with the placement of those controls (P7). No parent receives API access. Widget frames are disabled in Research. Standalone widgets keep their own listener and require that listener to be reachable.

For owner-only HTTPS without a Tailscale socket, use a separate viewer origin with an **authenticating reverse proxy** in front of the loopback listener.

```sh
loom serve /path/to/quilt --public-origin https://loom.example.org --research-parent https://desk.example.org
```

With `--public-origin`, the proxy handles authentication and TLS. Restrict access to the quilt owner on every route. Preserve the viewer’s Host, Origin, Sec-Fetch headers and response policies. Proxy the root, including assets and `/api/`, with a timeout longer than the 25-second state poll. Keep widget traffic off the proxy. Both options take a single origin without a path. Only a loopback parent may use HTTP. File launches and native confirmation dialogs run on the server. TeX and Org isolation uses the macOS sandbox where available. Provide process isolation separately on Linux.

## Know when the viewer has answered

Install the listener before assigning the frame URL. Accept messages only from the current frame and the configured viewer origin.

```ts
window.addEventListener('message', (event) => {
    if (event.origin !== loomOrigin || event.source !== frame.contentWindow) return;
    const message = event.data;
    if (message?.type !== 'loom.ready' || message.version !== 1 || typeof message.opened !== 'boolean') return;
    // The file list has arrived. opened says whether a tab was selected.
});
```

The message precedes any wait for compilation or label resolution. The viewer shows compile and navigation errors. No document text, selections, evaluation data or commands cross this channel. The host owns the return position, a timeout and retry if Loom is unavailable. Loom starts independently of the host.

## Optional owner-only desktop history

Ordinary Loom has no Git controls. On a private, single-owner desktop, run the history worker as a separate service. The worker needs a dedicated Git checkout rooted at the quilt, a writable Git directory, the quilt's lock under `.loom/local`, a Git identity and a private socket directory. Give only that worker a repository-specific SSH key. Keep the viewer and the programs it launches outside the key's filesystem. The viewer needs access to the socket and can mount the Git directory read-only.

Start from a clean clone with a verified common `main` and `origin/main`, with both fetch and push URLs exactly `git@github.com:OWNER/REPO.git`. Review the ignore file before enabling local history. Create the dedicated local branch with `git switch --no-track -c isaac-gpt/quant-checkpoints` and set `git config --local push.default nothing`. Keep that branch local. Never mirror all branches. The checkout is for this worker alone. Staged edits or another branch pause checkpoints.

Run `python -m loom.checkpoints /path/to/quilt OWNER/REPO /private/directory/history.sock` in the Loom environment. Set `LOOM_HISTORY_SOCKET` to that socket for the owner's viewer service. Settings → GitHub appears on the loopback viewer and for the authenticated owner on the private Tailscale socket described below. Every person with access to the loopback listener can publish. Restrict SSH forwarding to the owner. Do not expose this listener to other users through a tunnel, proxy or shared browser. The `--public-origin` option disables this API over HTTPS.

The worker checks approximately every ten seconds. It saves tracked changes and new non-ignored files after one quiet minute or five minutes of continuous work. It excludes local Loom state and common credential files. Check the ignore rules for any additional sensitive files. These commits remain on the desktop. They preserve attribution inside annotation logs and are not an off-machine backup. Inspect recovery points with `git log --first-parent` and read a previous file with `git show COMMIT:path`. No automatic pull or merge runs.

**Review changes** checkpoints immediately and compares that fixed snapshot with the last published tree. Inspect the files and diff. **Push to GitHub** publishes one new commit on main. Unreviewed local commits never become its parents. Newer edits wait for the next review. Reviews expire after fifteen minutes and when the worker restarts. A lost acknowledgement is reconciled with GitHub at the next review. A changed remote or truncated annotation log stops publication (P13). Resolve competing histories separately and preserve the local branch before making changes. Restarting the viewer leaves the history worker running.

## Coauthors using private Tailscale HTTPS

Run the same single Loom service as for SSH. Keep the SSH listener private to the owner. Give the service two environment variables, `LOOM_TAILSCALE_AUTHORS` for a trusted TOML file mounted read-only outside the quilt and `LOOM_TAILSCALE_SOCKET` for a dedicated Unix socket in a private, writable directory. The socket and configuration belong to the service account. The settings are read at server startup. Keep the file and socket away from other users, agents and untrusted programs. Never proxy the Tailscale origin directly to the owner’s TCP listener.

For example, with VDesk on port 8443 and Loom on 9443, use the desktop’s actual MagicDNS name and exact Tailscale logins in place of these examples.

```toml
origin = "https://desktop.example.ts.net:9443"
parent = "https://desktop.example.ts.net:8443"
owner = "owner@example.org"

[authors]
"owner@example.org" = "Owner"
"coauthor@example.org" = "Coauthor"
```

Omit `parent` to serve the standalone viewer alone over HTTPS. Keep the original `--research-parent` for SSH. Do not pass `--public-origin` alongside this configuration. With a socket at `/private/loom/serve.sock`, the desktop administrator runs `sudo tailscale serve --bg --https=9443 unix:/private/loom/serve.sock`. Use private Serve only. Check the mapping with `tailscale serve status`. The HTTPS listener requires exactly one Tailscale user login from Serve on every request. Tagged devices without a user identity and accounts absent from the table cannot enter. Grant network access to this port separately from your other desktop services. Changes to the allowlist require a Loom restart.

If a proxy sits between Serve and the socket, restrict its listener to Serve and require an allowed login on every route. Forward exactly one `Tailscale-User-Login` from Serve along with the browser’s Origin and Sec-Fetch headers. Keep the proxy and Loom allowlists in sync. Verify both the proxy policy and the Loom profile before inviting a coauthor.

Each login maps to a unique, stable public name. Keep names unchanged and never reassign an old name to someone else. Loom stores the public name with the act in the quilt. The login stays out of the annotation history. Settings → Profile shows the active signature. The owner retains existing settings and tabs. Each coauthor gets their own reading preferences, tabs and current location. Coauthors can comment, reply, propose, accept, edit on acceptance, discard and undo. The owner controls shared settings, desktop applications, GitHub publication and server restarts. The HTTPS viewer runs no widgets. Access through the owner's SSH port still acts as the owner regardless of who forwards it.

Before sharing a quilt, verify the identity in Profile, the original SSH route, the trusted Research parent, and a denied request from an unlisted account. For a disposable quilt, test one author proposing an edit and the other accepting, then check the two names in the suggestions log and the decision in Review.

## Optional desktop updates

The owner’s **Settings → Software updates** appears when the Linux viewer has a release file and a private supervisor socket. It shows the running release, the last successful installation and the last check. Check for updates only looks up a release. Update now checks again before building and before switching. Roll back returns to the previous installation and pauses automatic updates. Reload open tabs after saving drafts to pick up the new viewer. Updates never pull or publish quilt files.

The supervisor checks every 15 minutes when enabled. Only a completed successful push run of the configured GitHub Actions CI workflow on Loom’s main branch is eligible. The worker verifies Git ancestry from the installed revision through the candidate to main, then builds the paired viewer and Python environment from the locked dependencies in a disposable Linux namespace. The build cannot see the quilt, deployment key or systemd bus. The update service uses anonymous HTTPS. The owner must trust code merged to main, including changes to the history worker which runs with the publishing key.

The service is a separate, stable copy of `loom/src/loom/updater.py` running under Python 3.11 with the private installation directory as its one argument. Upgrade that supervisor explicitly when changing its protocol. The directory holds `source.git`, `releases/<commit>`, an atomic `current` link, `control/busy`, `control/updates.sock`, `config.json` and `state.json`. Only mount the control folder read-only in the viewer and checkpoint worker. Both use `LOOM_UPDATE_SOCKET` for the socket and take a shared lock beside it during writes. Mount the selected release read-only at `/opt/loom` in both services and set `LOOM_RELEASE_FILE=/opt/loom/revision` in the viewer. Keep the Git credentials in the checkpoint worker alone. Builds require Bubblewrap, Python 3.11, Git and the configured tools directory containing Node 22 with npm under `bin/` and uv under `py/bin/`.

Before switching, the supervisor checks for active writes and records the pending revision on disk. It restarts both services, checks the expected quilt and owner, refusal of anonymous access, both Research frame policies, the viewer entry scripts and the history socket. A failed check restores the previous release and skips the failed commit on later automatic checks. An interrupted switch is recovered when the supervisor restarts. A manual rollback to a release predating these controls requires the operator to resume updates from the supervisor socket. Rollback covers application files only. Preserve compatibility with existing quilt files and logs (P7, P13).
