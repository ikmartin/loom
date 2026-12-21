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

For private HTTPS, use a separate viewer origin with an **authenticating reverse proxy** in front of the loopback listener.

```sh
loom serve /path/to/quilt --public-origin https://loom.example.org --research-parent https://desk.example.org
```

Loom provides neither authentication nor TLS. Restrict access to the quilt owner on every route. Preserve the viewer’s Host, Origin, Sec-Fetch headers and response policies. Proxy the root, including assets and `/api/`, with a timeout longer than the 25-second state poll. Keep widget traffic off the proxy. Both options take a single origin without a path. Only a loopback parent may use HTTP. File launches and native confirmation dialogs run on the server. TeX and Org isolation uses the macOS sandbox where available. Provide process isolation separately on Linux.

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
