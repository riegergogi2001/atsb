# Updates over the network

ATSB Flasher can look for a newer version of itself and for new firmware, and download both. This page describes the format, for the server and for
whoever makes the files. **No server exists yet**: the address and the public key in `flasher/src/atsb/updates/config.py` are empty. With an empty
address the program contacts nobody and shows no update controls; with an empty key it refuses every update list.

## Files on the server

One folder with plain files, served over HTTPS. No program runs on the server, and it needs no secret.

| File | Content |
|---|---|
| `feed.json` | the update list |
| `feed.json.sig` | 64 bytes: the Ed25519 signature (RFC 8032) of exactly the bytes of `feed.json` |
| every file that the list names | firmware images and release files of ATSB Flasher |

- The certificate must be one that computers accept without a setting. Plain HTTP works only with `127.0.0.1`.
- Answer with status 200 and the file. A redirect is not followed, and the program asks for no other address.
- Upload the files first, then `feed.json` and `feed.json.sig` together. While only one of the two is new, the signature does not fit: the program refuses
  the list and tries again at its next check.
- Never change a file under the same name. A new version gets a new name.

## feed.json

```json
{
 "format": 1,
 "serial": 7,
 "flasher": {
  "version": "0.13.0",
  "notes": ["One short line for each change."],
  "files": {
   "macos-arm64": {"file": "ATSB-Flasher-0.13.0-macos.zip", "size": 61234567, "sha256": "..."},
   "windows-x64": {"file": "ATSB-Flasher-0.13.0.exe", "size": 51234567, "sha256": "..."}
  }
 },
 "firmware": [
  {"file": "example-1.5.0.bit", "size": 592283, "manifest": {"id": "example-1.5.0", "...": "..."}}
 ]
}
```

| Field | Rule |
|---|---|
| `format` | 1. A program refuses a format it does not know |
| `serial` | grows with every list. A program refuses one that is lower than the last it accepted or than `MIN_SERIAL` in `config.py`, or the same with other content. Raise `MIN_SERIAL` with each release |
| `flasher` | the newest program, or `null`. `notes`: up to 6 lines of up to 100 characters. Platforms: `macos-arm64`, `macos-x64`, `windows-x64` |
| `firmware` | one entry for each package. `manifest`: the whole manifest as in `boxes/<box>/<firmware>/`, with `payload_sha256`. Its `path` and `size` are the same as `file` and `size` |
| `file` | a plain name of letters, digits, `.`, `_` and `-`, up to 100 characters. Never a path or another address |

Limits: 1 MiB for the list, 64 MiB for an image, 512 MiB for a release file.

## What the program trusts

1. Nothing of the list is read before its signature fits the public key in the program. The last accepted list is stored with its signature, and both are
   checked again at each start; a stored list that is older than the last accepted one is ignored.
2. An image is first written under a temporary name. It gets its own name only after its size, its SHA-256 and all checks that need no connected stagebox: target, FPGA
   and hash of what would be sent. It must also hold no file of a manufacturer. The same is checked at
   each start.
3. A signed manifest then counts like one of the program, also its level **Proven**. **Whoever signs a list makes that promise**: see
   [levels](../boxes/README.md).
4. An update brings firmware for boxes, revisions and USB protocols that the program knows, never a box definition, a protocol or an official update. A manifest of
   the program wins over one of the list with the same id, the same image or the same version. A new version of a known firmware has exactly its `name` and `short`; a
   new firmware has names that no other firmware of the box has, nor an official one. An image that is known for another box is refused.
5. The checks of a write stay the same for every firmware, wherever it came from.

The program sends the name of the file it wants and the name of the server, nothing about the computer or its user. As with every web server, that server sees the network address.

An update never interrupts a write. While a window writes, checks or waits for a firmware, it asks nothing, downloads
nothing and changes no list; a running download stops. While another window writes, no check or download begins and no list changes; a download that
runs already goes on. New firmware appears in the version list. The version and the firmware that the page shows stay until the user
chooses another or starts the program again.

ATSB Flasher **does not replace itself**. It downloads and checks the file and shows it in Finder or Explorer; the user closes the program and opens the new one.
This was left out on purpose: a program that replaces itself needs rights, a way back and its own tests on each system.

## The key

A private key is a file with 64 random hexadecimal digits that only its owner can read, outside of every repository:

```bash
(umask 077; openssl rand -hex 32 > <private folder>/atsb-update-key)
python flasher/scripts/make_feed.py --key <private folder>/atsb-update-key --public
```

The second command prints the public key for `PUBLIC_KEY` in `config.py`. Keep a copy of the private key offline and never on the server. If it is lost, programs that
hold its public key get no more updates; if it is stolen, somebody else can sign firmware for them. In both cases only a new release with a new key helps.

## Make the folder

```bash
python flasher/scripts/make_feed.py --key <private folder>/atsb-update-key --images <folder with the images> --out <folder> \
    --program macos-arm64=ATSB-Flasher-0.13.0-macos.zip --version 0.13.0 --note "One short line."
```

If the script was stopped in the middle, the next run can end with "holds other files too" and a name: delete that file in the output folder and run it again.

Every manifest in `boxes/` goes into the list, with its image. The serial is one more than that of the list in `--out`; without that folder, give `--serial`. The
script opens the result with the code of the program and checks every file. If anything is wrong, the last folder stays. New files come first, the list last, then the files that it no longer names are
deleted; a file that was published before with other content is refused. All files can be read by everybody, as a web server needs. It uploads nothing.

Images that are given to others need the licence texts that [releasing](releasing.md#a-firmware) names. They are inside the program that downloads them; put them on the
server too if the folder can be browsed.

## Try it

`ATSB_UPDATE_URL` sets another address for one start. The key stays that of the program, so a trial needs a program from source with its public key in
`config.py`:

```bash
python -m http.server 8000 --bind 127.0.0.1 --directory <folder>
ATSB_UPDATE_URL=http://127.0.0.1:8000/ PYTHONPATH=src python -m atsb updates
```
