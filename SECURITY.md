# Security

## Report a problem

Open an [issue](https://github.com/riegergogi2001/atsb/issues/new). For a vulnerability, or private or manufacturer data that you found in this
repository, use **Report a vulnerability** on the [Security page](https://github.com/riegergogi2001/atsb/security) if it is there: such a report is
private. If it is not, say in the issue only that you found something and in which file, and do not repeat the data.

## What to know

- SoundGrid has no authentication, and the web page of the SD16 has no login. Anyone on the network can control gain and
  48 V. **Use a dedicated network.**
- The boxes supported today accept unsigned firmware over USB in their update mode. That is how a firmware is installed,
  and it means that physical access is full access.
- ATSB Flasher checks SHA-256 values. They detect damage and mix-ups; they do not prove who made a file. A built program is
  not signed. Only the [update list](docs/updates.md) is: whoever holds its private key can offer firmware as proven to every program with the public key.
- Fixes go into the next version only. Older versions get none.
- ATSB Flasher works offline too. It downloads updates from the release `updates` of this repository and
  nowhere else, and uses only what is signed, with nothing in the request about the computer or its user.
