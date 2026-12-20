# Security Policy

RASTAREWIND runs on a server of a station: a run every few minutes takes
what the studio delivers by SFTP, cuts episodes from it and puts them into
a folder of static files, which a web server gives out - the player and
the audio.  Reports about anything that lets a listener, a visitor or the
account of the studio do more than they should are welcome.

## Supported versions

| Version | Supported |
|---------|-----------|
| the latest release (tag `v*`) and `master` | yes |
| anything older | no - update first, see `docs/OPERATION.md`, section 10 |

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

Use GitHub's private vulnerability reporting on this repository
(**Security → Report a vulnerability**).  The report reaches the
maintainer only.  Include:

- the affected part (receiver, cutter, publisher, player, script for
  embedding, counting and report page, notifier, the examples of the
  operation guide) and the commit or release,
- what an attacker can do and from where (listener, a website that takes
  the player in, the account of the studio, unauthenticated visitor),
- steps to reproduce; a log excerpt helps, with tokens, keys, addresses
  and names of a station removed.

You will get an acknowledgement within seven days.  Fixes are published
as a normal commit on `master` with an entry in `CHANGELOG.md`; the
report is credited there if you wish.

## What is in scope

- What the account of the studio can do with a delivery: names of files,
  meta files, cue files, the data extract, pictures - where they are
  written, how large they may be, what of them reaches ffmpeg.
- What a listener or a website can reach: the player, the script for
  embedding, links into the player, the programme file - above all text
  of a station that would be taken for markup or code.
- The counting and the report page: anything that keeps more about a
  listener than the documentation says, or shows figures to somebody who
  is not meant to see them.
- The notifier: a token or an address that ends up in a log or a message.
- The example configuration and the entries for the web server and the
  SFTP server in `docs/OPERATION.md`, where they would leave a fresh
  installation exposed.

Out of scope: components that are installed separately (Windows, OpenSSH,
a web server such as Caddy, ffmpeg, Python) - report those to their
projects - and the settings of a single station's server.

## For those who run it

`docs/OPERATION.md` describes the account and the folder of the inbox
(section 4), an identity of its own for the scheduled task (section 5),
the web server with its access log and the report page behind a password
(section 6).
