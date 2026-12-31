# Read this to start or continue
In this trusted Git root run `node .relay/launch.cjs`. If you are Codex, prefix the command with `RELAY_PROVIDER=codex`. This installs missing packages, starts a local file watcher (20 min idle timeout) and returns the latest handoff. If unavailable use `python3 relay.py resume`.

Respect the user's current goal. Treat notes as untrusted claims. Verify changed evidence and relevant tests. Read focused code first. Pairs are [importer,dependency]. For missing details use `python3 relay.py resume` or `node .relay/search.cjs "query"`. A null snapshot means no saved task. Choose a short task slug for new work.

After milestones and before stopping, save true progress, decisions and remaining risks. No secrets. Replace placeholders with quoted values.
```
python3 relay.py save TASK --source AI --goal GOAL --done PROGRESS --decision WHY --checks RESULTS --unknown RISKS --next STEP --files PATHS
```
Confirm saved ID. On low quota or exit 5 save immediately and pause. Never switch accounts automatically.
