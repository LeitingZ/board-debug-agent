#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export XDG_CONFIG_HOME="$PWD/.kicad-local/config" XDG_CACHE_HOME="$PWD/.kicad-local/cache" XDG_DATA_HOME="$PWD/.kicad-local/share"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$XDG_DATA_HOME" evidence fixtures
python3 eda/build_schematic.py
for version in before after; do
  kicad-cli sch export netlist --format kicadxml --output "fixtures/tmp117-$version.xml" "eda/tmp117-$version.kicad_sch"
  kicad-cli sch export netlist --format allegro --output "fixtures/tmp117-$version.tel" "eda/tmp117-$version.kicad_sch"
  python3 - "$version" <<'PYCODE'
from pathlib import Path
import sys
v=sys.argv[1]
src=Path(f"eda/tmp117-{v}.kicad_sch")
for suffix in ("tel","xml"):
    f=Path(f"fixtures/tmp117-{v}.{suffix}")
    # Normalize only the source-path metadata; connection data remain unmodified.
    f.write_bytes(f.read_bytes().replace(str(src.resolve()).encode(),src.as_posix().encode()))
PYCODE
  python3 netlist.py "fixtures/tmp117-$version.tel" --connector J1 > "evidence/$version.json"
  python3 netlist.py "fixtures/tmp117-$version.xml" --connector J1 > "evidence/$version-xml.json"
  cmp "evidence/$version.json" "evidence/$version-xml.json"
done
python3 -m unittest discover -s tests -v 
diff -u --label before.json --label after.json evidence/before.json evidence/after.json > evidence/wiring.diff || test "$?" -eq 1
