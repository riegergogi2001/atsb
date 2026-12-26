# Updates over the network

ATSB Flasher can look for a newer version of itself and for new firmware, and download both. This page describes the format, for the server and for
whoever makes the files. They lie in one release of the public repository, always under the tag `updates`:
<https://github.com/riegergogi2001/atsb/releases/tag/updates>. Address and public key are in `flasher/src/atsb/updates/config.py`. With an empty
address the program contacts nobody and shows no update controls; with an empty key it refuses every update list.

## Files on the server

One folder with plain files, served over HTTPS: the files of a GitHub release, or any web server. No program runs there, and it needs no secret.

| File | Content |
|---|---|
| `feed.json` | the update list |
| `feed.json.sig` | 64 bytes: the Ed25519 signature (RFC 8032) of exactly the bytes of `feed.json` |
| every file that the list names | firmware images and release files of ATSB Flasher |

- The certificate must be one that computers accept without a setting. Plain HTTP works only with `127.0.0.1`.
- Answer with status 200 and the file. The program follows a redirect only once, only from `github.com`, and only to the two hosts from which GitHub hands out files (`MOVES` in
  `fetch.py`). It asks for no other address.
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

**A newer program is required.** As soon as an accepted list names a newer ATSB Flasher with a file for this kind of computer, the older one writes no ATSB firmware any more, also offline. The original firmware and
the end of a write that broke off stay possible. So put a program into the list only after its release works on every system it names.

**On a Mac, ATSB Flasher replaces itself** after one click: it downloads the archive, checks it against the signed list, unpacks it beside the running program, compares its identifier and version, and lets it pass its own self-test on
this computer. Then it ends, a small script changes the two names and opens the new one. If any of this fails, the old program stays or comes back (`platform/self_replace.py`). It asks for no rights: where it may not write, as on
a disk image, in the folder of another user, or before the program was moved out of the downloads, it shows the file and the user replaces the program. On Windows it always does that.

Started from outside of Applications, it offers to move there, once for each version (`platform/move_in.py`): it copies itself, takes the mark of a download off the copy, because macOS would otherwise go on running it from a
hidden place, and replaces an older copy of itself, never a newer one or another program. The downloaded file stays.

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

## Publish it on GitHub

The release `updates` is a pre-release, so that it is never shown as the newest version. Its files are those of the folder of `make_feed.py`, which stays with the owner of the key: the next list takes its serial from there.

1. Publish the release of ATSB Flasher first. Give its files in the folder a name with the version, such as `ATSB-Flasher-0.12.1-macos.zip`: a name is never used twice.
2. Upload the new files, then `feed.json` and `feed.json.sig`: `gh release upload updates <files>`, for these two with `--clobber`.
3. Try it with the released program: `ATSB-Flasher updates`.
4. Only then delete the files that the list no longer names.

Between the two files of step 2 the signature does not fit for some seconds. A program that asks just then keeps its last list and asks again at its next start.

## Try it

`ATSB_UPDATE_URL` sets another address for one start. The key stays that of the program, so a trial needs a program from source with its public key in
`config.py`:

```bash
python -m http.server 8000 --bind 127.0.0.1 --directory <folder>
ATSB_UPDATE_URL=http://127.0.0.1:8000/ PYTHONPATH=src python -m atsb updates
```
