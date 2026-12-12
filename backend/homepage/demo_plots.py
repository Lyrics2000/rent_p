"""Drawings of demo plots, since the demo photos have no land in them."""
import random
from pathlib import Path

GROUND = {
    'residential': ('#b98a5e', '#8faa62', '#a9774d'),
    'commercial': ('#b7a78f', '#93a071', '#a38b6c'),
    'agricultural': ('#7f9f4c', '#9cb85c', '#6b8a41'),
    'industrial': ('#b5a692', '#a39781', '#948669'),
    'mixed': ('#a8935f', '#8ea761', '#97804f'),
}


def draw_plot(path, name, zoning, width, depth, unit='ft'):
    """Writes an aerial view of a fenced plot with its measurements as an SVG."""
    rnd = random.Random(name)
    ground, plants, soil = GROUND[zoning]
    scale = min(330 / width, 250 / depth)
    w, h = max(width * scale, 130), max(depth * scale, 130)
    x, y = 400 - w / 2, 225 - h / 2
    shapes = []

    # Neighbouring land, as rows of fields in shades of the same ground
    top = -120
    while top < 620:
        tall, left = rnd.randint(90, 170), -160
        while left < 960:
            wide = rnd.randint(110, 240)
            shapes.append(f'<rect x="{left}" y="{top}" width="{wide - 5}" height="{tall - 5}" fill="{rnd.choice([ground, plants, soil])}" opacity="{rnd.uniform(.55, .95):.2f}"/>')
            if zoning == 'agricultural':
                shapes += [f'<path d="M{left} {top + n}h{wide - 5}" stroke="#4f6b2c" stroke-opacity=".22" stroke-width="3"/>' for n in range(8, tall - 8, 11)]
            left += wide
        top += tall
    for _ in range(70):
        shapes.append(f'<circle cx="{rnd.randint(-40, 840)}" cy="{rnd.randint(-40, 540)}" r="{rnd.randint(5, 15)}" fill="{rnd.choice(["#4d6b33", "#5d7d3c", "#3f5a2b"])}" opacity=".85"/>')

    beacons = ''.join(f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="8" fill="#fff" stroke="#fb4e2e" stroke-width="4"/>'
                      for cx in (x, x + w) for cy in (y, y + h))
    label = 'font-family="Arial, sans-serif" font-weight="700" fill="#262626" text-anchor="middle"'

    def tag(cx, cy, text):
        wide = len(text) * 12 + 24
        return (f'<rect x="{cx - wide / 2:.0f}" y="{cy - 18:.0f}" width="{wide}" height="34" rx="17" fill="#fff"/>'
                f'<text x="{cx:.0f}" y="{cy + 6:.0f}" font-size="20" {label}>{text}</text>')

    Path(path).write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500" width="1600" height="1000">'
        f'<rect width="800" height="500" fill="{ground}"/>'
        f'<g transform="rotate({rnd.choice([-7, -4, 4, 7])} 400 250)">{"".join(shapes)}'
        '<rect x="-160" y="412" width="1120" height="52" fill="#8d8378"/>'
        '<path d="M-160 438H960" stroke="#fff" stroke-width="4" stroke-dasharray="26 20" opacity=".8"/>'
        f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" fill="{soil}"/>'
        f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" fill="#fb4e2e" fill-opacity=".2" stroke="#fb4e2e" stroke-width="6"/>'
        f'{beacons}</g>'
        f'{tag(400, y + h - 34, f"{width:,} {unit}")}{tag(400, y + 40, f"{depth:,} {unit} deep")}'
        '</svg>')
