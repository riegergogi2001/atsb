# Web page of the SD16

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

One page for every firmware of the SD16: what is changed here is changed in all of them.

| File | Content |
|---|---|
| `page.txt` | the markup; it names `style.txt` and `script.txt` |
| `style.txt` | how it looks: the front panel of the box, drawn without a picture |
| `script.txt` | what it does: reads the state, sends the changes |
| `pack_page.py` | puts them together for one firmware and compresses the result |
| `deflate.py` | compresses the page, about 100 bytes smaller than zlib |
| `test_pack_page.py`, `test_deflate.py` | their tests |
| `test_hold.py` | test of the 48 V button: its lines of `script.txt`, run in node with keys and pointer |

The names end in `.txt` because the publication rules of the repository know no other type for them.

## What only one firmware has

A firmware keeps its own parts of the page in one file of its folder, for the SoundGrid firmware
[`fw/web/soundgrid.txt`](../soundgrid/fw/web/soundgrid.txt). A part begins behind a line that is `{{name}}` and nothing else.
The three files above say `{{name}}` where the part belongs, in the middle of a line too. `pack_page.py` is called with the file of the
firmware that is being built:

```sh
python3 pack_page.py ../soundgrid/fw/web/soundgrid.txt web_page.h web_page.bin
```

A firmware that has no part of a name gets nothing in its place, so its page carries no byte of what belongs to another one: the
program memory beside which the page lies is full. A part that the page asks for nowhere stops the packing.

Rules for a change:

- What every firmware shows goes into the three common files, and reads only the fields that every firmware gives
  (`fw/web_state.h` of each).
- What one firmware shows goes into its own file. A new place for it needs a new `{{name}}` in the common files, which changes
  nothing for the others.
- Each firmware tests its packed page with its own program (`make test-net` of the SoundGrid firmware).
