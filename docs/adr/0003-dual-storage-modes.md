# Dual storage modes for owned vs shared repositories

Status: accepted

The local workspace mixes personal repositories with shared company GitLab repositories (`sc.supermap.com`) and third-party open-source clones. Committing personal verification configs or appending `Verified:` commit trailers to shared team repositories would pollute team history and risk breaking team commit-lint rules.

We therefore support two storage modes: **Repo Mode** (default for owned repos: versioned `.verify/` + `REVIEW.md` + commit trailers) and **Local-Overlay Mode** (default for shared/company domains: configs and audit stamps stored externally under `~/.local/state/dev-verify/`, leaving the repo working tree and commit messages untouched).
