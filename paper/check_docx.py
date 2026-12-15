"""Optional local comparison with an unmodified linked DOCX. No uploads or Word needed."""
import argparse
import csv
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
NS = {"w":"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
      "a":"http://schemas.openxmlformats.org/drawingml/2006/main"}
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
URL = "https://github.com/hrqz007/stard-agentic-retrieval/tree/v1.3.0"


def compare(file, lang, results, figures, anonymous=False):
    with ZipFile(file) as z:
        def part(name):
            return ET.fromstring(z.read("word/" + name))
        rels = {r.get("Id"):r.get("Target") for r in part("_rels/document.xml.rels")}
        doc = part("document.xml")
        tables = doc.findall(".//w:tbl",NS)
        images = doc.findall(".//a:blip",NS)
        if len(tables) != 6 or len(images) != 6:
            raise ValueError("Expected six tables and six embedded images")
        if anonymous:
            for name in z.namelist():
                if name.endswith((".xml",".rels")) and any(s in z.read(name).lower() for s in (b"hrqz007",b"stard-agentic-retrieval",b"file://")):
                    raise ValueError("Identifying link or local path in " + name)
        elif not any(rels.get(link.get(RID+"id")) == URL for link in doc.findall(".//w:hyperlink",NS)):
            raise ValueError("Expected the revised repository link: " + URL)
        for i,tab in enumerate(tables,1):
            rows = [["".join(t.text or "" for t in cell.findall(".//w:t",NS))
                     for cell in row.findall("w:tc",NS)] for row in tab.findall("w:tr",NS)]
            with (results/f"table{i}.csv").open(encoding="utf-8-sig",newline="") as f:
                expected = list(csv.reader(f))
            # Table IV uses two merged header rows in Word and one flat header in CSV.
            if i == 4:
                rows, expected = rows[2:], expected[1:]
            if rows != expected:
                raise ValueError(f"Table {i} mismatch")
        for i,img in enumerate(images,1):
            content = z.read("word/" + rels[img.get(RID+"embed")])
            if content != (figures/f"fig{i}.png").read_bytes():
                raise ValueError(f"Figure {i} differs from the reference PNG")
    print(f"PASS {lang}: link policy, all six table bodies and all six embedded PNGs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("docx",type=Path)
    parser.add_argument("--lang",choices=["en","zh"],default="en")
    parser.add_argument("--anonymous",action="store_true",help="Check a blinded review file for author links instead of requiring the repository URL")
    parser.add_argument("--results",type=Path,default=ROOT/"paper/results")
    args = parser.parse_args()
    sub = "zh" if args.lang=="zh" else ""
    compare(args.docx,args.lang,args.results/sub,ROOT/"figures"/sub,args.anonymous)
