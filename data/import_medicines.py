"""Load India's Common Drug Codes, so medicines can be found by typing a few letters.

    python data/import_medicines.py --download --accept-licence
    python data/import_medicines.py --folder /path/to/CDCI_flat_files --accept-licence

The list is not part of this project. It is the "Common Drug Codes for India (Flat Files Package)",
(c) C-DAC / NRCeS, Pune, under CC BY 4.0. It contains SNOMED CT content, whose use is governed by the SNOMED CT
Affiliate License, and the package allows redistribution within India. Read its License.txt before using it:
https://www.nrces.in/services/national-releases

It holds names only: no interactions and no advice. The result is data/medicines.db, which git ignores.
"""

import argparse
import csv
import io
import sys
import urllib.request
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from backend.services.medicine_list import MedicineList  # noqa: E402

# A copy kept by the Open Healthcare Network, India, with the original licence beside it.
COPY = "https://raw.githubusercontent.com/ohcnetwork/cdci/main/data/source/BrandMaster.txt"


def read_brands(text: str):
    rows = csv.reader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE)
    header = [h.strip() for h in next(rows)]
    code, name = header.index("Identifier"), header.index("Brand Name")
    return ((r[code].strip(), r[name].strip()) for r in rows if len(r) > max(code, name))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--download", action="store_true", help=f"fetch about 14 MB from {COPY}")
    source.add_argument("--folder", type=Path, help="a folder holding BrandMaster.txt from the official package")
    parser.add_argument("--accept-licence", action="store_true", help="you have read the licence and it covers your use")
    args = parser.parse_args()
    if not args.accept_licence:
        print(__doc__)
        print("Nothing was imported. Read the licence, then run this again with --accept-licence.")
        return 1
    if args.download:
        print("Downloading about 14 MB...")
        with urllib.request.urlopen(COPY, timeout=120) as r:
            text = r.read().decode("utf-8-sig")
    else:
        text = (args.folder / "BrandMaster.txt").read_text(encoding="utf-8-sig")
    medicines = MedicineList()
    print(f"{medicines.build(read_brands(text)):,} medicines are ready to search. Saved in {medicines.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
