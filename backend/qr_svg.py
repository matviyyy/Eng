"""Minimal Pure-Python ISO/IEC 18004 QR Code SVG Generator (Versions 1-6, Byte Mode, ECC-L).

Zero external dependencies — used to render crisp, scannable Wi-Fi LAN QR codes locally in Settings
without calling any external image API.
"""

from __future__ import annotations

# Version specs for ECC-L (single block for V1-V5; V6 is 2 blocks so V1-V5 covers up to 106 bytes!)
# Format: (version, total_codewords, ec_codewords, alignment_centers)
_VERSION_SPECS: list[tuple[int, int, int, tuple[int, ...]]] = [
    (1, 26, 7, ()),
    (2, 44, 10, (6, 18)),
    (3, 70, 15, (6, 22)),
    (4, 100, 20, (6, 26)),
    (5, 134, 26, (6, 30)),
]

# GF(256) tables (primitive poly 0x11D)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, root)
        poly = nxt
    return poly


def _rs_encode(data: list[int], ec_count: int) -> list[int]:
    gen = _rs_generator(ec_count)
    rem = [0] * ec_count
    for b in data:
        factor = b ^ rem[0]
        rem = rem[1:] + [0]
        if factor != 0:
            for j in range(ec_count):
                rem[j] ^= _gf_mul(gen[j + 1], factor)
    return rem


def _format_bits(ec_bits: int, mask: int) -> int:
    data = (ec_bits << 3) | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ (0x537 if (rem >> 9) & 1 else 0)
    return ((data << 10) | rem) ^ 0x5412


def _make_matrix(text: str) -> list[list[bool]]:
    payload = text.encode("utf-8")
    spec = None
    for s in _VERSION_SPECS:
        ver, total_cw, ec_cw, _ = s
        data_cw = total_cw - ec_cw
        # Overhead: 4-bit mode + 8-bit length = 12 bits -> max bytes = data_cw - 2
        if len(payload) <= data_cw - 2:
            spec = s
            break
    if spec is None:
        raise ValueError("URL занадто довгий для локального QR-коду (макс. 106 байт)")

    ver, total_cw, ec_cw, align = spec
    data_cw = total_cw - ec_cw
    size = 17 + 4 * ver

    # 1. Encode data bits (Byte mode 0100 + 8-bit length + bytes + terminator + pad bytes)
    bits: list[int] = []

    def push_bits(val: int, length: int) -> None:
        for shift in range(length - 1, -1, -1):
            bits.append((val >> shift) & 1)

    push_bits(0b0100, 4)
    push_bits(len(payload), 8)
    for b in payload:
        push_bits(b, 8)

    cap_bits = data_cw * 8
    push_bits(0, min(4, cap_bits - len(bits)))
    while len(bits) % 8 != 0:
        bits.append(0)
    data_bytes = [
        sum(bits[i + k] << (7 - k) for k in range(8))
        for i in range(0, len(bits), 8)
    ]
    pad_cycle = (0xEC, 0x11)
    p_idx = 0
    while len(data_bytes) < data_cw:
        data_bytes.append(pad_cycle[p_idx & 1])
        p_idx += 1

    codewords = data_bytes + _rs_encode(data_bytes, ec_cw)
    all_bits = [(cw >> shift) & 1 for cw in codewords for shift in range(7, -1, -1)]

    # 2. Place function patterns
    mat: list[list[bool]] = [[False] * size for _ in range(size)]
    is_fn: list[list[bool]] = [[False] * size for _ in range(size)]

    def set_fn(r: int, c: int, val: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            mat[r][c] = val
            is_fn[r][c] = True

    # Finder patterns + separators
    for fr, fc in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = fr + dr, fc + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_fn(r, c, in_outer and (on_border or in_center))

    # Timing patterns
    for i in range(8, size - 8):
        bit = (i % 2 == 0)
        if not is_fn[6][i]:
            set_fn(6, i, bit)
        if not is_fn[i][6]:
            set_fn(i, 6, bit)

    # Alignment patterns
    for ar in align:
        for ac in align:
            if is_fn[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = max(abs(dr), abs(dc)) != 1
                    set_fn(ar + dr, ac + dc, val)

    # Dark module + reserve format info strips
    set_fn(size - 8, 8, True)
    for i in range(9):
        if i != 6:
            is_fn[8][i] = True
            is_fn[i][8] = True
    for i in range(8):
        is_fn[8][size - 1 - i] = True
        is_fn[size - 1 - i][8] = True

    # 3. Zig-zag data placement
    bit_idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for dc in (0, -1):
                c = col + dc
                if not is_fn[row][c]:
                    mat[row][c] = bool(all_bits[bit_idx]) if bit_idx < len(all_bits) else False
                    bit_idx += 1
        upward = not upward
        col -= 2

    # 4. Choose best mask (0..7) by penalty score
    def mask_cond(m: int, r: int, c: int) -> bool:
        if m == 0:
            return (r + c) % 2 == 0
        if m == 1:
            return r % 2 == 0
        if m == 2:
            return c % 3 == 0
        if m == 3:
            return (r + c) % 3 == 0
        if m == 4:
            return ((r // 2) + (c // 3)) % 2 == 0
        if m == 5:
            return ((r * c) % 2) + ((r * c) % 3) == 0
        if m == 6:
            return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
        return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0

    def apply_mask(m: int) -> list[list[bool]]:
        out = [row[:] for row in mat]
        for r in range(size):
            for c in range(size):
                if not is_fn[r][c] and mask_cond(m, r, c):
                    out[r][c] = not out[r][c]
        # Write format bits (ECC-L => ec_bits = 0b01)
        f = _format_bits(0b01, m)
        for i in range(6):
            out[8][i] = bool((f >> (14 - i)) & 1)
        out[8][7] = bool((f >> 8) & 1)
        out[8][8] = bool((f >> 7) & 1)
        out[7][8] = bool((f >> 6) & 1)
        for i in range(6):
            out[5 - i][8] = bool((f >> (5 - i)) & 1)
        for i in range(8):
            out[8][size - 1 - i] = bool((f >> i) & 1)
        for i in range(7):
            out[size - 7 + i][8] = bool((f >> (14 - i)) & 1)
        return out

    def penalty(grid: list[list[bool]]) -> int:
        score = 0
        # Runs in rows and cols
        for r in range(size):
            run = 1
            for c in range(1, size):
                if grid[r][c] == grid[r][c - 1]:
                    run += 1
                    if run == 5:
                        score += 3
                    elif run > 5:
                        score += 1
                else:
                    run = 1
        for c in range(size):
            run = 1
            for r in range(1, size):
                if grid[r][c] == grid[r - 1][c]:
                    run += 1
                    if run == 5:
                        score += 3
                    elif run > 5:
                        score += 1
                else:
                    run = 1
        # 2x2 blocks
        for r in range(size - 1):
            for c in range(size - 1):
                v = grid[r][c]
                if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                    score += 3
        # Dark balance
        dark = sum(1 for r in range(size) for c in range(size) if grid[r][c])
        pct = (dark * 100) // (size * size)
        score += (abs(pct - 50) // 5) * 10
        return score

    best_grid = None
    best_pen = 10**9
    for m in range(8):
        g = apply_mask(m)
        p = penalty(g)
        if p < best_pen:
            best_pen = p
            best_grid = g
    return best_grid or mat


def generate_qr_svg(text: str, module_px: int = 5, border: int = 3) -> str:
    """Renders a crisp, standalone SVG QR code for the given short text/URL."""
    grid = _make_matrix(text)
    n = len(grid)
    dim = (n + border * 2) * module_px
    paths: list[str] = []
    for r in range(n):
        for c in range(n):
            if grid[r][c]:
                x = (c + border) * module_px
                y = (r + border) * module_px
                paths.append(f"M{x},{y}h{module_px}v{module_px}h-{module_px}z")
    d = "".join(paths)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'width="{dim}" height="{dim}" shape-rendering="crispEdges" role="img" aria-label="QR Code">'
        f'<rect width="{dim}" height="{dim}" fill="#ffffff" rx="8"/>'
        f'<path d="{d}" fill="#0f172a"/>'
        f"</svg>"
    )
