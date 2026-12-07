"""Pure-Python QR Code SVG generator (Byte mode, ECC Level L, Versions 1-10) for R15/R4."""

# Version capacities in bytes for ECC Level L (Versions 1 to 10)
_BYTE_CAPACITY_L = {
    1: 17,
    2: 32,
    3: 53,
    4: 78,
    5: 106,
    6: 134,
    7: 154,
    8: 192,
    9: 230,
    10: 271,
}

# Total data codewords and Reed-Solomon EC codewords per block for ECC Level L
# Tuple: (total_data_codewords, num_blocks_g1, data_cw_g1, num_blocks_g2, data_cw_g2, ec_cw_per_block)
_EC_TABLE_L = {
    1: (19, 1, 19, 0, 0, 7),
    2: (34, 1, 34, 0, 0, 10),
    3: (55, 1, 55, 0, 0, 15),
    4: (80, 1, 80, 0, 0, 20),
    5: (108, 1, 108, 0, 0, 26),
    6: (136, 2, 68, 0, 0, 18),
    7: (156, 2, 78, 0, 0, 20),
    8: (194, 2, 97, 0, 0, 24),
    9: (232, 2, 116, 0, 0, 30),
    10: (274, 2, 68, 2, 69, 18),
}

# Alignment pattern center coordinates per version
_ALIGNMENT_CENTERS = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
}

# Precomputed format info strings (15 bits) for ECC Level L (01) and mask patterns 0..7
_FORMAT_INFO_L = [
    0x77C4,
    0x72F3,
    0x7DAA,
    0x789D,
    0x662F,
    0x6318,
    0x6C41,
    0x6976,
]

# Precomputed version info strings (18 bits) for Versions 7..10
_VERSION_INFO = {
    7: 0x07C94,
    8: 0x085BC,
    9: 0x09A99,
    10: 0x0A4D3,
}

# GF(256) exp and log tables with primitive polynomial 0x11D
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


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree):
    poly = [1]
    for i in range(degree):
        next_poly = [0] * (len(poly) + 1)
        factor = _GF_EXP[i]
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, factor)
        poly = next_poly
    return poly


def _rs_encode(data, ec_len):
    gen = _rs_generator(ec_len)
    rem = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = rem[i]
        if coef != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], coef)
    return rem[len(data):]


def _select_version(byte_len):
    for version in range(1, 11):
        if byte_len <= _BYTE_CAPACITY_L[version]:
            return version
    raise ValueError(f"Payload too long for QR code ({byte_len} bytes > 271)")


def _encode_codewords(payload_bytes, version):
    total_dc, b1, c1, b2, c2, ec_len = _EC_TABLE_L[version]
    bits = []

    def push(val, width):
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    push(0b0100, 4)                                    # Byte mode indicator
    push(len(payload_bytes), 8 if version <= 9 else 16)
    for byte in payload_bytes:
        push(byte, 8)

    capacity_bits = total_dc * 8
    terminator = min(4, capacity_bits - len(bits))
    push(0, terminator)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_cw = []
    for i in range(0, len(bits), 8):
        val = 0
        for bit in bits[i:i + 8]:
            val = (val << 1) | bit
        data_cw.append(val)

    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(data_cw) < total_dc:
        data_cw.append(pad_bytes[pad_idx % 2])
        pad_idx += 1

    blocks = []
    ec_blocks = []
    offset = 0
    for count, size in ((b1, c1), (b2, c2)):
        for _ in range(count):
            block = data_cw[offset:offset + size]
            offset += size
            blocks.append(block)
            ec_blocks.append(_rs_encode(block, ec_len))

    interleaved = []
    max_data_len = max(len(b) for b in blocks)
    for i in range(max_data_len):
        for block in blocks:
            if i < len(block):
                interleaved.append(block[i])
    for i in range(ec_len):
        for ec in ec_blocks:
            interleaved.append(ec[i])
    return interleaved


def _build_matrix(version):
    size = 17 + 4 * version
    modules = [[0] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def set_mod(r, c, val):
        if 0 <= r < size and 0 <= c < size:
            modules[r][c] = 1 if val else 0
            reserved[r][c] = True

    def place_finder(top, left):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_mod(r, c, in_outer and (on_border or in_center))

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    centers = _ALIGNMENT_CENTERS[version]
    for r_center in centers:
        for c_center in centers:
            if reserved[r_center][c_center]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    on_edge = abs(dr) == 2 or abs(dc) == 2
                    is_center = dr == 0 and dc == 0
                    set_mod(r_center + dr, c_center + dc, on_edge or is_center)

    for i in range(8, size - 8):
        if not reserved[6][i]:
            set_mod(6, i, i % 2 == 0)
        if not reserved[i][6]:
            set_mod(i, 6, i % 2 == 0)

    set_mod(size - 8, 8, 1)  # Dark module

    for i in range(9):
        if i != 6:
            reserved[8][i] = True
            reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
    for i in range(7):
        reserved[size - 1 - i][8] = True

    if version >= 7:
        v_bits = _VERSION_INFO[version]
        for i in range(18):
            bit = (v_bits >> i) & 1
            r = i // 3
            c = size - 11 + (i % 3)
            set_mod(r, c, bit)
            set_mod(c, r, bit)

    return size, modules, reserved


def _mask_bit(mask_id, r, c):
    if mask_id == 0:
        return (r + c) % 2 == 0
    if mask_id == 1:
        return r % 2 == 0
    if mask_id == 2:
        return c % 3 == 0
    if mask_id == 3:
        return (r + c) % 3 == 0
    if mask_id == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask_id == 5:
        return ((r * c) % 2 + (r * c) % 3) == 0
    if mask_id == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _apply_format(modules, mask_id):
    size = len(modules)
    fmt = _FORMAT_INFO_L[mask_id]
    coords_a = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
                (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    coords_b = [(size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8), (size - 5, 8), (size - 6, 8), (size - 7, 8),
                (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5), (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1)]
    for i in range(15):
        bit = (fmt >> (14 - i)) & 1
        ra, ca = coords_a[i]
        rb, cb = coords_b[i]
        modules[ra][ca] = bit
        modules[rb][cb] = bit


def _penalty(modules):
    size = len(modules)
    score = 0
    for r in range(size):
        run = 1
        for c in range(1, size):
            if modules[r][c] == modules[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    for c in range(size):
        run = 1
        for r in range(1, size):
            if modules[r][c] == modules[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    for r in range(size - 1):
        for c in range(size - 1):
            total = modules[r][c] + modules[r][c + 1] + modules[r + 1][c] + modules[r + 1][c + 1]
            if total in (0, 4):
                score += 3
    return score


def render_qr_svg(text, box_size=4, border=2):
    """Encode `text` as a QR code and return a standalone SVG string."""
    payload = text.encode("utf-8")
    version = _select_version(len(payload))
    codewords = _encode_codewords(payload, version)
    data_bits = [(cw >> shift) & 1 for cw in codewords for shift in range(7, -1, -1)]

    size, base_modules, reserved = _build_matrix(version)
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
                if not reserved[row][c]:
                    base_modules[row][c] = data_bits[bit_idx] if bit_idx < len(data_bits) else 0
                    bit_idx += 1
        upward = not upward
        col -= 2

    best_modules = None
    best_score = None
    for mask_id in range(8):
        candidate = [row[:] for row in base_modules]
        for r in range(size):
            for c in range(size):
                if not reserved[r][c] and _mask_bit(mask_id, r, c):
                    candidate[r][c] ^= 1
        _apply_format(candidate, mask_id)
        score = _penalty(candidate)
        if best_score is None or score < best_score:
            best_score = score
            best_modules = candidate

    dim = (size + border * 2) * box_size
    rects = []
    for r in range(size):
        for c in range(size):
            if best_modules[r][c]:
                x = (c + border) * box_size
                y = (r + border) * box_size
                rects.append(f'<rect x="{x}" y="{y}" width="{box_size}" height="{box_size}"/>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'width="{dim}" height="{dim}" role="img" aria-label="Clearance verification QR code" '
        f'shape-rendering="crispEdges">'
        f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>'
        f'<g fill="#111827">{"".join(rects)}</g>'
        f"</svg>"
    )