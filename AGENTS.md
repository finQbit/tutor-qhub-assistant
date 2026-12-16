# Local rules

[Accepted ADRs](https://github.com/finQbit/quantum-hub-design/blob/main/decisions/README.md)
on `main` of quantum-hub-design are the source of platform decisions.
Follow [WORKFLOW.md](https://github.com/finQbit/quantum-hub-design/blob/main/WORKFLOW.md)
for the work process.

- Use `agent/QH-<number>-<topic>` branches. Only a human merges to `main`.
- This repository is public. Keep internal addresses, secrets and private
  details out of files and pull requests.

## Commands

1. Install Make, uv and Node.js with `mise trust && mise install`.
2. Run `mise exec -- make setup` to install dependencies.
   Use uv to run Python. It reads the version from `.python-version`.
3. Keep `mise exec -- make dev` running during preview work and watch its log.
4. Run `mise exec -- make check` for both Python and frontend checks.

See [README.md](README.md) for fixtures, debugging and full verification with Docker.
