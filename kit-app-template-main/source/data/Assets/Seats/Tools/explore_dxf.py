"""Explore the Skandinavium DXF to understand layers, entity types, and data."""
import ezdxf
import os
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.normpath(os.path.join(SCRIPT_DIR, "..")), "Data")
DXF_PATH = os.path.join(DATA_DIR, "260113 Scandinavium Arenaplan.dxf")

doc = ezdxf.readfile(DXF_PATH)
msp = doc.modelspace()

layer_counts = defaultdict(lambda: defaultdict(int))
for e in msp:
    layer_counts[e.dxf.layer.strip()][e.dxftype()] += 1

print("=== ALL LAYERS (with entity counts) ===")
for layer in sorted(layer_counts.keys()):
    types = layer_counts[layer]
    total = sum(types.values())
    types_str = ", ".join(f"{t}:{c}" for t, c in sorted(types.items()))
    print(f"  {layer:40s}  total={total:5d}  ({types_str})")

seat_layers = [l for l in layer_counts if "STOLNUMMER" in l]
row_layers = [l for l in layer_counts if "RADNUMMER" in l]

print(f"\n=== SEAT LAYERS ({len(seat_layers)}) ===")
for l in sorted(seat_layers):
    text_count = layer_counts[l].get("TEXT", 0) + layer_counts[l].get("MTEXT", 0)
    print(f"  {l}: {text_count} texts")

print(f"\n=== ROW LABEL LAYERS ({len(row_layers)}) ===")
for l in sorted(row_layers):
    text_count = layer_counts[l].get("TEXT", 0) + layer_counts[l].get("MTEXT", 0)
    print(f"  {l}: {text_count} texts")

print("\n=== SAMPLE SEAT DATA (first 5 per layer) ===")
for layer in sorted(seat_layers):
    print(f"\n  Layer: {layer}")
    count = 0
    for e in msp.query(f'TEXT[layer=="{layer}"]'):
        if count >= 5:
            break
        txt = e.dxf.text.strip()
        x, y, z = e.dxf.insert.x, e.dxf.insert.y, getattr(e.dxf.insert, 'z', 0)
        rot = float(getattr(e.dxf, "rotation", 0.0))
        print(f"    text={txt:5s}  x={x:10.1f}  y={y:10.1f}  z={z:6.1f}  rot={rot:7.2f}")
        count += 1

print("\n=== SAMPLE ROW LABEL DATA (first 5 per layer) ===")
for layer in sorted(row_layers):
    print(f"\n  Layer: {layer}")
    count = 0
    for e in msp.query(f'TEXT[layer=="{layer}"]'):
        if count >= 5:
            break
        txt = e.dxf.text.strip()
        x, y, z = e.dxf.insert.x, e.dxf.insert.y, getattr(e.dxf.insert, 'z', 0)
        rot = float(getattr(e.dxf, "rotation", 0.0))
        print(f"    text={txt:5s}  x={x:10.1f}  y={y:10.1f}  z={z:6.1f}  rot={rot:7.2f}")
        count += 1

print("\n=== COORDINATE RANGES (all seat texts) ===")
xs, ys = [], []
for layer in seat_layers:
    for e in msp.query(f'TEXT[layer=="{layer}"]'):
        xs.append(e.dxf.insert.x)
        ys.append(e.dxf.insert.y)
if xs:
    print(f"  X range: {min(xs):.1f} to {max(xs):.1f}  (span: {max(xs)-min(xs):.1f})")
    print(f"  Y range: {min(ys):.1f} to {max(ys):.1f}  (span: {max(ys)-min(ys):.1f})")
    print(f"  Centroid: ({sum(xs)/len(xs):.1f}, {sum(ys)/len(ys):.1f})")
    print(f"  Total seat texts: {len(xs)}")

sections = set()
for layer in seat_layers:
    if "-" in layer:
        sections.add(layer.split("-", 1)[0])
print(f"\n=== SECTIONS: {sorted(sections)} ===")

for section in sorted(sections):
    upper_layer = f"{section}-STOLNUMMER"
    lower_layer = f"{section}-STOLNUMMER_TELE"
    row_layer = f"{section}-RADNUMMER"

    upper_count = sum(1 for _ in msp.query(f'TEXT[layer=="{upper_layer}"]'))
    lower_count = sum(1 for _ in msp.query(f'TEXT[layer=="{lower_layer}"]'))
    row_count = sum(1 for _ in msp.query(f'TEXT[layer=="{row_layer}"]'))

    row_nums = set()
    for e in msp.query(f'TEXT[layer=="{row_layer}"]'):
        row_nums.add(e.dxf.text.strip())

    print(f"  {section}: upper={upper_count}, lower(TELE)={lower_count}, "
          f"row_labels={row_count}  rows={sorted(row_nums, key=lambda x: (len(x), x))}")
