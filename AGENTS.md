# Working on Split

After each change, run
`python3 bench.py "$(mktemp -d)/policy.json" --tasks publish --languages gilt blood rust c --rounds 3`
with the current release build of `gilt` on `PATH`. Check output parity and
report missing tools or failures before the next change. Skip agent and token
trials unless explicitly requested. Preserve frozen protocols and raw evidence.
