#!/usr/bin/env python3
"""Import the anime arts used as fastfetch logos.

Source: https://emojicombos.com/anime-ascii-art (user-submitted copy & paste
art). Kept: braille arts the site does not mark as sensitive, deduplicated,
then resized to one common size close to fastfetch's info block (see
TARGET_LINES / MAX_WIDTH / STRETCH below). Output goes
to config/shell/fastfetch/.config/fastfetch/ascii/NNN-<keyword>.txt and replaces the
previous import; other files there (your own arts) are kept.

    python3 scripts/fastfetch-ascii-import.py [--list] [saved-page.html]
    python3 scripts/fastfetch-ascii-import.py --fit ART.txt...

--fit resizes your own braille arts in place to the same size as the imported
ones (arts already that size, or not pure braille, are left alone).

Arts that read badly at this size are listed by source id in
scripts/fastfetch-ascii-reject.txt; --list prints the id of every written art,
so add a line there to drop one for good.
"""

import hashlib
import html
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path

URL = 'https://emojicombos.com/anime-ascii-art'
OUT = Path(__file__).resolve().parent.parent / 'config/shell/fastfetch/.config/fastfetch/ascii'
REJECT = Path(__file__).resolve().with_name('fastfetch-ascii-reject.txt')
# Source arts outside this range are skipped: tiny ones turn blocky when
# enlarged and huge ones lose too much detail when reduced.
MIN_LINES, MAX_LINES, MAX_COLUMNS = 10, 60, 120
# Every art is resized to TARGET_LINES (narrower than MAX_WIDTH columns, else
# shorter, but at least MIN_TARGET_LINES) so it matches the ~11-line info block.
TARGET_LINES, MIN_TARGET_LINES, MAX_WIDTH = 14, 10, 44
# Height/width correction on top of keeping each art's proportions. Known round
# shapes (Chiikawa, Hello Kitty) come out right at 1.0 on WezTerm's cells
# (JetBrains Mono 14, line_height 1.2); raise it if faces look flattened.
STRETCH = 1.0
# A reduced dot is drawn when at least this share of its source area is drawn.
INK = 0.4
# Arts that come out mostly solid (shaded fills) turn into blobs at this size.
MAX_COVERAGE = 0.55
SKIP_KEYWORDS = {'adult', 'adult female', 'ecchi', 'hentai', 'lewd', 'nsfw', 'sexy'}
BRAILLE_DOTS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))  # dot row -> (left, right) bits
GENERIC = {
    'adorable', 'aesthetic', 'animation', 'anime', 'anime ascii art', 'anime dot art', 'anime eyes',
    'anime girl', 'anime girl ascii art', 'anime girl dot art', 'anime girl text art', 'anime text art',
    'ascii art', 'asia', 'cartoon', 'comic', 'comic book', 'comic strip', 'comics', 'cool', 'cuddly',
    'cute', 'cute anime', 'cute dot art', 'cutecore', 'cutesy', 'dot art', 'eyes', 'female', 'funny',
    'girl', 'girly', 'heart', 'japan', 'japanese', 'japanese language', 'japón', 'kawaii', 'love',
    'manga', 'mangá', 'meme', 'otaku', 'sketch', 'text art', 'tokyo', 'woman',
}


def columns(line):
    return sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in line)


def blank(line):
    return not line.strip('\u2800 ')


def arts(page):
    for block in re.split(r'<div class="box-module combo-ctn', page)[1:]:
        if 'sensitive-item-blur' in block:
            continue
        body = re.search(r'class="emojis"[^>]*>(.*?)</div>', block, re.S)
        if not body:
            continue
        text = re.sub(r'<[^>]+>', '', re.sub(r'<br\s*/?>', '\n', body.group(1)))
        lines = [line.rstrip() for line in html.unescape(text).replace('\\n', '\n').split('\n')]
        while lines and blank(lines[-1]):
            lines.pop()
        while lines and blank(lines[0]):
            lines.pop(0)
        keywords_at = block.find('class="keywords"')
        keywords = re.findall(r'<a href="/[^"]*">([^<]*)</a>', block[keywords_at:keywords_at + 2000])
        yield lines, keywords


def dot_grid(lines):
    """Braille lines -> rows of booleans (two dots per cell, four rows per line)."""
    width = max(map(len, lines))
    grid = []
    for line in lines:
        cells = [ord(c) - 0x2800 if c != ' ' else 0 for c in line.ljust(width, '\u2800')]
        for left, right in BRAILLE_DOTS:
            grid.append([bool(v & bit) for v in cells for bit in (left, right)])
    return grid


def braille(grid):
    """Rows of booleans -> braille lines (inverse of dot_grid)."""
    lines = []
    for top in range(0, len(grid), 4):
        cells = [0] * (len(grid[0]) // 2)
        for (left, right), row in zip(BRAILLE_DOTS, grid[top:top + 4]):
            for x in range(len(cells)):
                cells[x] |= (left if row[2 * x] else 0) | (right if row[2 * x + 1] else 0)
        lines.append(''.join(chr(0x2800 + v) for v in cells).rstrip())
    while lines and blank(lines[-1]):
        lines.pop()
    return lines


def resize(lines, target_lines=TARGET_LINES, max_width=MAX_WIDTH, stretch=STRETCH):
    """Resize a braille art to target_lines (or narrower than max_width).

    Returns None for arts that are not pure braille, or that would end up
    shorter than MIN_TARGET_LINES because they are very wide.
    """
    if any(c != ' ' and not '\u2800' <= c <= '\u28ff' for line in lines for c in line):
        return None
    src = dot_grid(lines)
    height, width = len(src), len(src[0])
    rows = target_lines * 4
    cols = round(width * rows / height / stretch)
    if cols > max_width * 2:
        cols = max_width * 2
        rows = round(height * cols * stretch / width)
    if rows < MIN_TARGET_LINES * 4:
        return None
    rows, cols = -(-rows // 4) * 4, -(-cols // 2) * 2
    samples = 3  # per axis inside each target dot's source area
    grid = []
    for ty in range(rows):
        row = []
        for tx in range(cols):
            ink = 0
            for sy in range(samples):
                y = min(height - 1, int((ty + (sy + 0.5) / samples) * height / rows))
                for sx in range(samples):
                    ink += src[y][min(width - 1, int((tx + (sx + 0.5) / samples) * width / cols))]
            row.append(ink >= INK * samples * samples)
        grid.append(row)
    return braille(grid)


def coverage(lines):
    """Share of drawn dots."""
    grid = dot_grid(lines)
    return sum(map(sum, grid)) / (len(grid) * len(grid[0]))


def name(keywords):
    for keyword in keywords:
        if keyword.lower() not in GENERIC:
            slug = re.sub(r'[^a-z0-9]+', '-', keyword.lower()).strip('-')[:24]
            if slug:
                return slug
    return 'anime'


def source_id(text):
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def fit(path):
    """Resize one art file in place; returns what happened."""
    text = path.read_text(encoding='utf-8').replace('$$', '$')
    # Emoji and other stray symbols cannot be scaled with the dots (and are two
    # cells wide); they become empty space.
    stray = sum(1 for c in text if c not in ' \n' and not '\u2800' <= c <= '\u28ff')
    text = ''.join(c if c in ' \n' or '\u2800' <= c <= '\u28ff' else ' ' for c in text)
    lines = [line.rstrip() for line in text.splitlines()]
    while lines and blank(lines[0]):
        lines.pop(0)
    while lines and blank(lines[-1]):
        lines.pop()
    if not lines:
        return 'empty, left alone'
    if len(lines) <= TARGET_LINES and max(map(columns, lines)) <= MAX_WIDTH and not stray:
        return 'already fits'
    resized = resize(lines)
    if not resized:
        return 'not pure braille or too wide, left alone'
    path.write_text('\n'.join(resized).replace('$', '$$') + '\n', encoding='utf-8')
    dropped = f', {stray} stray symbols dropped' if stray else ''
    return f'{len(lines)} -> {len(resized)} lines, {max(map(columns, resized))} columns{dropped}'


def main():
    args = sys.argv[1:]
    if args[:1] == ['--fit']:
        for art in args[1:]:
            print(f'{art}: {fit(Path(art))}')
        return
    listing = '--list' in args
    args = [a for a in args if a != '--list']
    rejected = set()
    if REJECT.exists():
        rejected = {line.split('#')[0].strip() for line in REJECT.read_text().splitlines()} - {''}
    if args:
        page = Path(args[0]).read_text(encoding='utf-8')
    else:
        request = urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0'})
        page = urllib.request.urlopen(request, timeout=60).read().decode('utf-8')
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob('[0-9][0-9][0-9]-*.txt'):
        old.unlink()
    seen, count = set(), 0
    for lines, keywords in arts(page):
        text = '\n'.join(lines)
        if text in seen or source_id(text) in rejected or not MIN_LINES <= len(lines) <= MAX_LINES:
            continue
        if SKIP_KEYWORDS & {k.lower() for k in keywords}:
            continue
        if max(map(columns, lines)) > MAX_COLUMNS:
            continue
        seen.add(text)
        resized = resize(lines)
        if not resized or coverage(resized) > MAX_COVERAGE:
            continue
        text = '\n'.join(resized)
        count += 1
        # fastfetch reads $1..$9 in logo files as colour codes; $$ is a literal $.
        target = OUT / f'{count:03d}-{name(keywords)}.txt'
        target.write_text(text.replace('$', '$$') + '\n', encoding='utf-8')
        if listing:
            print(source_id('\n'.join(lines)), target.name)
    print(f'{count} arts in {OUT}')


if __name__ == '__main__':
    main()
