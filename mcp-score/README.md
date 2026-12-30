# Synthfide MCP Transparency Score

[中文](README.zh.md)

A free, public score for every server in the [official MCP Registry](https://registry.modelcontextprotocol.io), built from 12 checks anyone can verify. Servers found only in other directories (mcp.so, Docker MCP Registry, awesome-mcp-servers) are scored too, see below. Each server gets a page at `https://synthfide.com/mcp/s/<name>/` and JSON data; scored servers also show a tier medal, and a score card where one has been made.

The score measures public, verifiable project information. It is not a security audit, endorsement or guarantee of reliability.

## Checks (rules v1.1)

| Group | Check | Points |
|---|---|---:|
| Identity & source | Publisher namespace verified by the MCP Registry | 10 |
| Identity & source | Source or homepage link listed | 5 |
| Identity & source | Source ownership cross-checked (the `io.github` namespace owner owns the repo, the repo declares this exact Registry name in server.json, package.json `mcpName` or README `mcp-name:`, or a remote endpoint is served under the namespace domain) | 15 |
| Transparency | Usage documentation found (README, or a reachable docs page that mentions MCP for hosted servers) | 10 |
| Transparency | License declared (LICENSE file or package license) | 5 |
| Transparency | Version history published (2+ releases or a CHANGELOG) | 5 |
| Transparency | Security reporting channel (SECURITY.md, or an RFC 9116 security.txt with Contact and a current Expires for hosted servers) | 5 |
| Release & availability | Package found, or HTTPS endpoint declared (npm, PyPI, GHCR) | 10 |
| Release & availability | Declared package version is published | 10 |
| Release & availability | Install or connection steps documented | 10 |
| Maintenance | Listed as active, not archived | 5 |
| Maintenance | Recent maintenance evidence (6 months 10, 12 months 7, 24 months 4, older 2) | 10 |

- Every check is **verified**, **not met yet**, **not applicable** (removed from the total) or **not checked yet** (shown as points pending).
- Score = points earned ÷ points of completed, applicable checks × 100. Checks we could not complete never count against a project; they are shown as pending, and 100 is shown only when every applicable check is verified.
- A number is published once evidence coverage reaches 80%.
- Stars, downloads, brand size, claiming a page and paying for any Synthfide service never add points.
- The score uses public project information. Separately, [Try it](https://synthfide.com/mcp/try/) checks [fixed questions](trials/tasks.json) against public documentation. After opening a connection, we read the tool list once and call a read-only tool at most once per question, with 15 seconds and 1,000,000 bytes per response. Only text counts. We leave links unopened. The daily snapshot keeps the inputs, exact phrases and results. When no call was made, it records the step and reason. We run exercises with the daily scan. Once the full run finishes, we can repeat the exercises that day if there is time before midnight UTC. `history.py --trials-file` saves results when the tool list and all exercise timestamps match the scan day. Otherwise the day’s scores are saved without that run. Tools outside the list have no exercise note. Listed tools awaiting results show “In the public exercise list; first results are not out yet”. Within a run, a question with no result shows “Not verified”. Questions skipped because a server asked us to wait show that no call was made and why. A repeat keeps the original scoring time, scores and check results. Direct runs with `--trials` use the current UTC day. Exercises leave transparency scores, tiers and transparency rankings unchanged. “Find a tool for a task” uses exercise results as one source of evidence. Once the new version is published, you can select an earlier version in [Daily Records](https://synthfide.com/mcp/archive/) to see its list, signature and available time proofs.

## Tiers and score card

| Tier | Score |
|---|---|
| Diamond · Galaxy | 100, held for 30 days in a row under the same rules |
| Platinum · Nebula | 98–100 |
| Gold · Sun | 90–97 |
| Silver · Moon | 80–89 |
| Bronze · Meteor | 60–79 |
| Starter · Stardust | 0–59 |

A score is shown once the completed checks cover 80% of the applicable points. Until then the page says "Score coming soon" and lists the checks still to complete; the JSON carries the same list as `pending_checks` and an explanation in `pending_note` (English and Chinese). These checks run again automatically in the next daily scan, and the score appears as soon as they finish. Nothing is needed from the project; keeping the repository and website listed in the Registry entry public and reachable helps them finish. The JSON for each server carries `tier`, `percentile` (share of scored servers with a strictly lower score) and `weekly_change` (against the record from 7 days earlier, when one exists under the same rules). Ask your agent for your score and it can show your score card: a 1200×630 image under 100 KB, also used as the share image. Cards are made for claimed servers first, then by score.

## Claim your page

Add `.github/synthfide.json` to the repository listed in your Registry entry (servers on your own domain can use `https://<domain>/.well-known/synthfide.json`):

```json
{ "servers": ["io.github.you/your-server"] }
```

- Only the repository listed in the official Registry entry counts. Forks and repositories found only in package metadata do not.
- Each server is verified on its own. One account can claim any number of servers.
- The claim is tied to the repository's and owner's GitHub ids, so a rename keeps it. It is re-checked for each server on every scan. Removing the server from the file ends the claim at once; if the file is gone, the claim ends after two scans at least 20 hours apart confirm it. The real owner can always claim again the same way.
- Claiming does not affect the Transparency Score, regular ranking or search order. It shows a "claim verified" note linking to the file.
- Claiming more servers adds nothing. What counts is the score, and the score comes only from public evidence.
- Early Claim: the first 500 owners to claim get a numbered Early Claim mark on one of their servers and are listed on the Early Claim page. One place per owner (GitHub account or organisation, or registered domain), per repository and per server; open to servers in the Registry at launch; places never reopen. It recognizes early participation only and does not affect the Transparency Score, regular ranking or search order. Places left and the list: https://synthfide.com/mcp/early/ (data: `/mcp/api/early.json`).
- Your coding agent can do this for you: every page has a copyable prompt.

## Servers outside the official Registry

Servers that are listed in other public directories but not in the official MCP Registry are scored too:

| Directory | How it is read |
|---|---|
| [mcp.so](https://mcp.so/) | Sitemap and server pages, which its robots.txt allows: about one page a second, only new or changed pages, within one hour a day; a 403 or 429 stops reading until the next day |
| [Docker MCP Registry](https://github.com/docker/mcp-registry) (MIT) | `source.project` of each server |
| [awesome-mcp-servers](https://github.com/punkpeye/awesome-mcp-servers) (MIT) and [wong2/awesome-mcp-servers](https://github.com/wong2/awesome-mcp-servers) (MIT) | Repository links in the list |

- From a directory we take only the GitHub repository it lists, plus the one-line description from the MIT-licensed lists. Every point comes from our own reading of GitHub, npm and PyPI, as for a Registry server.
- A repository is added only when no Registry entry lists it. Its name is `github.com/<owner>/<repo>` in lower case, and its page says where it was discovered, with a link to each listing.
- Scoring: the namespace check is met once the server is published to the official MCP Registry. Ownership and declared version do not apply. A package counts when its npm or PyPI metadata points back to the same repository. All other checks are the same. These servers are ranked apart from Registry servers.
- When a directory cannot be read, or its list shrinks by more than half at once, its last full list is kept.

## How often evidence is read

Scores are recomputed every day. Evidence for a server is read again on the same day when its Registry entry changes, when its repository gets a new commit on the default branch or changes name, owner or archive status, or when its claim file changes. Claimed servers are checked every day. All other evidence is read again at least once a week. Each server page shows the date its evidence was last read.

## Daily history

Full daily records are public for the latest three UTC dates, ending on the newest full scan. Earlier fingerprints, signatures and time proofs stay public. A date moves only after its private copy checks out. A delayed backup leaves the public files in place. [Storage and manual cleanup](RETENTION.md)

完整记录公开最近 3 个 UTC 自然日，以最新一次完整扫描日为准。早期指纹、签名和时间证明永久公开。私有副本核对通过后才移走记录，备份延迟时保留公开文件。[保存与手动清理](RETENTION.md)

For each Registry server, the first observation sets a starting point. The server page and `check_mcp` show changes from the last 30 days, with before and after values. Change records are kept for 90 days. When an installation source or a known repository owner changes, or a remote tool adds or removes a named input, `check_mcp` recommends checking again and gives the latest date such a change was seen. A version update alone does not trigger this reminder.

Once a day we ask each network address we can read whether it answers. We send no sign-in details and call no tool. The server page and `check_mcp` show how many of the daily checks in the last 30 days got a normal answer, once at least 7 were counted. Signing in first or being asked to slow down also counts as a normal answer. An address is marked as not answering only after two attempts at least 10 minutes apart. Unclear results, such as a refusal that may apply only to our machines, are not counted. The record starts on the day of the first check and does not affect the score. The daily results are on the `mcp-uptime` branch.

We compare the top-level input names in complete public tool lists. A new input is highlighted if its name or description suggests it may accept a path, URL, command or code. This is a clue from the wording. We do not run the tool or save the description. A name outside the allowed format appears as a short identifier starting with `#`.

[Check one day's files](https://synthfide.com/mcp/archive/) or run `python verify_daily.py YYYY-MM-DD` with Python 3.12 and `cryptography` 50 or later. A saved daily JSON file also works in place of the date. For a local copy of the full `mcp-data` branch, add `--ledger PATH` and keep the original line endings. Use `--private PATH` with a full Git clone of the private ledger to check all four original files. Use `--key ed25519.pub` with a public key you saved earlier to require a matching signature.

After publication, Synthfide asks the [Internet Archive](https://help.archive.org/help/save-pages-in-the-wayback-machine/) to save the signed list, its signature, the daily list and the public key. Each attempt goes into `archive/mirrors.jsonl` on `mcp-data`. The archive page links to copies that matched the published files when read back. When all four links are available, run `python verify_daily.py YYYY-MM-DD --mirror URL` with the Wayback link to that day's manifest. The script looks up the three other links in the log. The page command supplies all four links directly. Each copy must match its exact capture time. The script checks earlier records, history and time proofs using GitHub. Newer branch records are compared with the saved daily list, without checking the live site.

Under `/mcp/archive/`, `YYYY-MM-DD.json` lists the rules, the Git version of the data, SHA-256 values for that day's compressed snapshot, latest.json.gz, events.jsonl and manifest.jsonl, the previous list's SHA-256 (null on day one) and the public key's SHA-256 (null if unsigned). The paths are relative to `history/`. Each line of `chain.jsonl` is the exact daily file, compact UTF-8 JSON with sorted keys and one final LF. The optional `.json.sig` is the Ed25519 signature over these bytes. `ed25519.pub` holds the raw public key in Base64.

The script checks available time proofs. Add `--time` to require at least one verified proof. The timestamp shows the time recorded by the service. If the signed timestamp specifies an accuracy range, the script adds that margin to give the latest time by which the list existed. A later run can add a proof after the scan date.

- The RFC 3161 timestamp service receives the list's SHA-256. OpenSSL checks the reply (`.json.tsr`) with the certificate chain (`.json.tsa.pem`).
- For signed lists, [Sigstore Rekor](https://rekor.sigstore.dev) receives the public list, its hash, signature and public key to check the original Ed25519 signature. The public log records the hash, signature and key. The `.json.rekor` file includes the entry ID, index, signed time and proof of inclusion.
- Full runs retry missing proofs without holding up publication. Set the repository or environment variable `SYNTHFIDE_TSA_URLS` to RFC 3161 addresses in priority order, separated by commas or whitespace. The default is `https://freetsa.org/tsr`. The verifier trusts the FreeTSA root and local trusted roots. Additional services must return their signing certificate and any intermediate certificates.
- Existing `.json.ots` files stay available. Only full verification of those older proofs requires the optional `ots` client.

Every day the scanner saves a full record of every scored server (rules version, all 12 check results, score, version, repository) and a list of what changed since the day before. Each day's file is linked to all earlier days by a SHA-256 hash chain, so past records cannot be rewritten unnoticed. Check it yourself with `python history.py verify <dir>`. Each day the head of the chain (`history/manifest.jsonl` on the `mcp-data` branch) is also signed through GitHub artifact attestations and recorded in the public Sigstore transparency log, which gives every day an independent timestamp: `gh attestation verify manifest.jsonl -R synthfide/synthfide`. Week-over-week score changes are shown only when a comparable record from 7 days earlier exists under the same rules.

## Add the missing files in one step

Each server page lists the files that would settle the checks it has not met yet, filled in from its Registry entry: `SECURITY.md` (where to report privately), `CHANGELOG.md`, a `README.md` or install steps for an existing README (only when the entry names a package found at its declared version, or an endpoint, that starts the server), `server.json` (the published entry), and `LICENSE` (GitHub's license picker). When the default branch is known and the file is short enough for a GitHub address, a new file opens on GitHub already filled in, ready to save (otherwise copy or download it); install steps for an existing README and a `server.json` under another name open the file to edit; the license opens GitHub's license picker (or choosealicense.com when the branch is not known). Every file with text can also be copied or downloaded, and one copyable text asks a coding agent to add them all. The number beside each file is how far the score rises by the published formula; ≈ marks an estimate while some checks are still being read. The same list is in each server's JSON as `fixes`. Nothing is written to any repository by Synthfide.

## Improvement history

Each server’s `improvements` list in `/mcp/api/<name>.json` compares consecutive daily records under the same rules, newest first. Each date is the day the scan recorded the change. `checks` lists newly met checks and `improved` lists checks that earned more points but still have room to improve. A score increase adds `from` and `to`. A promotion adds `tier_from` and `tier_to`, including Diamond after 30 consecutive days at 100. A pending check that finishes by itself adds no entry. The separate change history still includes declines.

When there are improvements, the server page shows them. Once the page is claimed, use the copy button to share the latest dated entry in your README in the page’s language. When the scan detects a new commit on the default branch of a server with missing items, or an updated Registry entry, it prioritizes that server for a recheck.

## Most improved this week

[synthfide.com/mcp/improved](https://synthfide.com/mcp/improved/) thanks the official Registry servers whose score rose most over the last full week (Monday to Sunday, UTC): the daily records of the two Sundays are compared, under the same rules. A server is listed only when at least one check went from not met to met (or to more points); a check that was only waiting to be read does not count, and neither do the two maintenance checks (recent maintenance, and active and not archived), which can change without the project doing anything. A server is compared only when every check of its earlier record had been read. Renewed every Monday; data in `/mcp/api/improved.json`. It does not change the score, ranking or search order.

## Data for agents

- One server: `https://synthfide.com/mcp/api/<name>.json`
- All servers: `https://synthfide.com/mcp/api/index.json`
- Ecosystem report: [synthfide.com/mcp/report](https://synthfide.com/mcp/report/), its numbers in `https://synthfide.com/mcp/report/data.json`. Rebuilt daily from the same records as the per-server files; check it with `python report.py verify` (add `--full` to recompute every number from every server's file).

## Run it yourself

```bash
python scan.py registry data/registry.json
python sources.py fetch data/sources --budget-minutes 60   # optional: other directories
python sources.py merge data/registry.json data/sources
python scan.py signals data/registry.json data/signals.json [--github-api] [--budget-minutes 240]
python build.py data/registry.json data/signals.json _site --only-scanned --sources data/sources
```

The commands above use Python 3.10 or later and its built-in tools. The tests require Python 3.11 or later. Wrong data? [Open an issue](https://github.com/synthfide/synthfide/issues/new?labels=mcp-score).
