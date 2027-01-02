# Bundled Skillenai client

The plugin uses a byte-for-byte copy of `src/skillenai` from
[skillenai-python](https://github.com/skillenai/skillenai-python) at the
[recorded commit](revision). This lets `python scripts/agent.py` run offline
commands without installing packages. Make client changes upstream.

To verify this copy, run the following from the plugin checkout with a trusted
local clone of the SDK that contains the recorded commit.

```sh
python scripts/vendor_sdk.py ../skillenai-python
```

To update, append `--update FULL_COMMIT_SHA` with the reviewed SDK commit.
The script reads tracked files directly from Git and ignores local modifications.
Review package layout changes manually. Run the check again, inspect the diff,
then run `python -m pytest` and `python scripts/portable_skills.py check`.
Commit the snapshot and revision together.
