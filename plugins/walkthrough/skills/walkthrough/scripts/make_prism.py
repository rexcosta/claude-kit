#!/usr/bin/env python3
"""Make assets/prism.js, the copy of Prism that build puts into each walkthrough page, from the npm package of Prism.

For the people who change the plugin: a review does not use this script. It reads a downloaded package
(prismjs-<version>.tgz), makes sure that its sha512 is INTEGRITY, and writes the files
package/components/prism-<part>.min.js of PARTS, without changes and in that sequence, after a comment with the
version, the source, and the license of Prism. Python 3.9, standard library only.

For a new version of Prism, download https://registry.npmjs.org/prismjs/-/prismjs-<version>.tgz, set VERSION and
INTEGRITY (the "integrity" of that version on the npm registry), and run the script again.

Usage: python3 -I make_prism.py TARBALL
"""
import base64
import hashlib
import json
import os
import sys
import tarfile
from typing import List, Optional, Sequence

VERSION = "1.30.0"
INTEGRITY = "sha512-DEvV2ZF2r2/63V+tK8hQvrR2ZGn10srHbXviTlcv7Kpzw8jWiNTqbVgjO3IY8RxrrOUF8VPMQQFysYYYv0YZxw=="
# Each part after the parts that it needs (components.json of the package). yaml is before markdown: when the Markdown
# part loads, it makes its rule for the YAML at the start of a file from the YAML rules, if they are there.
PARTS = ("core", "markup", "css", "clike", "javascript", "c", "cpp", "csharp", "java", "kotlin", "swift", "ruby",
         "markup-templating", "php", "python", "yaml", "markdown", "json", "typescript", "jsx", "tsx", "bash")
ASSET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "prism.js")

HEADER = """/*! Prism {version}: made by make_prism.py from the npm package prismjs {version}
    (prismjs-{version}.tgz, {integrity}).
    The files components/prism-<part>.min.js, without changes, in this sequence:
    {parts}.

{license}
*/
"""


def integrity(data: bytes) -> str:
    """The integrity value of npm for `data`: "sha512-" and the SHA-512 digest in base64."""
    return "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")


def _member(tar: tarfile.TarFile, name: str) -> str:
    try:
        f = tar.extractfile(name)
    except KeyError:
        f = None
    if f is None:
        raise ValueError("the package has no file %s" % name)
    return f.read().decode("utf-8")


def make(tarball: str, version: str = VERSION, expected: str = INTEGRITY, parts: Sequence[str] = PARTS) -> str:
    """The text of assets/prism.js from the package `tarball`. Raise ValueError if the package is not the expected one."""
    with open(tarball, "rb") as f:
        data = f.read()
    found = integrity(data)
    if found != expected:
        raise ValueError("the sha512 of %s is %s, not %s" % (os.path.basename(tarball), found, expected))
    with tarfile.open(tarball, "r:gz") as tar:
        package = json.loads(_member(tar, "package/package.json"))
        if package.get("version") != version:
            raise ValueError("the package has the version %s, not %s" % (package.get("version"), version))
        license_text = _member(tar, "package/LICENSE")
        code = [_member(tar, "package/components/prism-%s.min.js" % part) for part in parts]
    if "*/" in license_text:
        raise ValueError("the license text has */, which ends the comment at the top of prism.js")
    header = HEADER.format(version=version, integrity=expected, parts=", ".join(parts),
                           license=license_text.rstrip("\n"))
    return header + "".join(part + "\n" for part in code)


def main(argv: Optional[List[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Usage: python3 -I make_prism.py TARBALL", file=sys.stderr)
        return 2
    try:
        text = make(args[0], VERSION, INTEGRITY, PARTS)
    except (OSError, ValueError, tarfile.TarError) as e:
        print("Error: %s" % e, file=sys.stderr)
        return 1
    path = os.path.normpath(ASSET)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("Wrote %s (%d bytes)." % (path, len(text.encode("utf-8"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
