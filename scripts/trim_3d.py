"""Remove the language donut and the star and fork counts from the 3D contribution chart.

The stats card already shows languages in the profile's colours, so the chart's donut
repeats it in clashing ones. The chart has no setting for this, so this step deletes those
parts after github-profile-3d-contrib v0.9.3 draws them. If a future version draws them
differently, nothing matches and the file is left as it is.
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)

DONUT = "translate(40, 520)"                                        # donut and its legend
ICONS = {"translate(608, 802), scale(2)", "translate(736, 802), scale(2)"}  # star and fork icons
COUNTS = {("650", "830"), ("772", "830")}                           # the numbers beside them


def trim(path):
    tree = ET.parse(path)
    removed = 0
    for parent in list(tree.iter()):
        for child in list(parent):
            tag = child.tag.split("}")[-1]
            transform = child.get("transform", "")
            if tag == "g" and (transform == DONUT or transform in ICONS):
                parent.remove(child)
                removed += 1
            elif tag == "text" and (child.get("x"), child.get("y")) in COUNTS:
                parent.remove(child)
                removed += 1
    if removed != 5:
        print(f"{path}: expected 5 parts, found {removed}. Left unchanged.")
        return
    tree.write(path, encoding="unicode", xml_declaration=False)
    print(f"{path}: removed the donut, star and fork counts.")


if __name__ == "__main__":
    for name in sys.argv[1:] or ["profile-3d-contrib/profile-dark.svg", "profile-3d-contrib/profile-light.svg"]:
        if Path(name).exists():
            trim(name)
