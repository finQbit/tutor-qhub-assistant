# Local rules

Follow [quantum-hub-design](https://github.com/finQbit/quantum-hub-design)
for platform decisions and [WORKFLOW.md](https://github.com/finQbit/quantum-hub-design/blob/main/WORKFLOW.md)
for the work process.

- Use `agent/QH-<number>-<topic>` branches. Only a human merges to `main`.
- This repository is public. Keep internal addresses, secrets and private
  details out of files and pull requests.

## Commands

1. Install tools with `mise trust && mise install`.
2. Run `mise exec -- make setup` to install dependencies.
3. Keep `mise exec -- make dev` running during preview work and watch its log.
4. Run `mise exec -- make check` for both Python and frontend checks.

See [README.md](README.md) for fixtures, debugging and full verification with Docker.
