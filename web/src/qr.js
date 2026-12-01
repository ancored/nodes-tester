// Minimal ISO/IEC 18004 QR code generator (Byte mode, ECC level L, versions 1-10).
// Zero dependencies, deterministic, safe for SSR and browser.

const GF_EXP = new Uint8Array(512)
const GF_LOG = new Uint8Array(256)
for (let i = 0, x = 1; i < 255; i++) {
  GF_EXP[i] = x
  GF_EXP[i + 255] = x
  GF_LOG[x] = i
  x = (x << 1) ^ (x & 0x80 ? 0x11d : 0)
}
const gfMul = (a, b) => (a && b ? GF_EXP[GF_LOG[a] + GF_LOG[b]] : 0)

function rsGenerator(degree) {
  let poly = [1]
  for (let i = 0; i < degree; i++) {
    const next = new Array(poly.length + 1).fill(0)
    const factor = GF_EXP[i]
    for (let j = 0; j < poly.length; j++) {
      next[j] ^= poly[j]
      next[j + 1] ^= gfMul(poly[j], factor)
    }
    poly = next
  }
  return poly
}

function rsRemainder(data, eccLen) {
  const gen = rsGenerator(eccLen)
  const buf = new Uint8Array(data.length + eccLen)
  buf.set(data)
  for (let i = 0; i < data.length; i++) {
    const coef = buf[i]
    if (!coef) continue
    for (let j = 0; j < gen.length; j++) buf[i + j] ^= gfMul(gen[j], coef)
  }
  return buf.slice(data.length)
}

// Version specs for ECC level L (versions 1..10): [dataBytes, eccPerBlock, blocks1, data1, blocks2, data2, align]
const VERSIONS = [
  null,
  [19, 7, 1, 19, 0, 0, []],
  [34, 10, 1, 34, 0, 0, [6, 18]],
  [55, 15, 1, 55, 0, 0, [6, 22]],
  [80, 20, 1, 80, 0, 0, [6, 26]],
  [108, 26, 1, 108, 0, 0, [6, 30]],
  [136, 18, 2, 68, 0, 0, [6, 34]],
  [156, 20, 2, 78, 0, 0, [6, 22, 38]],
  [194, 24, 2, 97, 0, 0, [6, 24, 42]],
  [232, 30, 2, 116, 0, 0, [6, 26, 46]],
  [274, 18, 2, 68, 2, 69, [6, 28, 50]],
]

function encodeBytes(text) {
  const bytes = new TextEncoder().encode(String(text || ''))
  let ver = 1
  while (ver < VERSIONS.length) {
    const cap = VERSIONS[ver][0]
    const hdrBytes = ver < 10 ? 2 : 3
    if (bytes.length + hdrBytes <= cap) break
    ver++
  }
  if (ver >= VERSIONS.length) throw new Error('Text too long for QR v10-L')

  const [dataCap] = VERSIONS[ver]
  const bits = []
  const push = (val, len) => { for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1) }

  push(0b0100, 4) // Byte mode
  push(bytes.length, ver < 10 ? 8 : 16)
  for (const b of bytes) push(b, 8)
  const maxBits = dataCap * 8
  for (let i = 0; i < 4 && bits.length < maxBits; i++) bits.push(0)
  while (bits.length % 8 !== 0) bits.push(0)

  const codewords = []
  for (let i = 0; i < bits.length; i += 8) {
    let b = 0
    for (let j = 0; j < 8; j++) b = (b << 1) | bits[i + j]
    codewords.push(b)
  }
  let pad = 0
  while (codewords.length < dataCap) codewords.push(pad++ % 2 === 0 ? 0xec : 0x11)
  return { ver, codewords: Uint8Array.from(codewords) }
}

function interleave(ver, raw) {
  const [, eccLen, b1, d1, b2, d2] = VERSIONS[ver]
  const dataBlocks = []
  const eccBlocks = []
  let offset = 0
  for (let i = 0; i < b1; i++) {
    const blk = raw.slice(offset, offset + d1)
    offset += d1
    dataBlocks.push(blk)
    eccBlocks.push(rsRemainder(blk, eccLen))
  }
  for (let i = 0; i < b2; i++) {
    const blk = raw.slice(offset, offset + d2)
    offset += d2
    dataBlocks.push(blk)
    eccBlocks.push(rsRemainder(blk, eccLen))
  }
  const out = []
  const maxD = Math.max(d1, d2)
  for (let i = 0; i < maxD; i++) for (const blk of dataBlocks) if (i < blk.length) out.push(blk[i])
  for (let i = 0; i < eccLen; i++) for (const blk of eccBlocks) out.push(blk[i])
  return out
}

function bchFormat(mask) {
  const data = (0b01 << 3) | mask // ECC-L = 01
  let d = data << 10
  for (let i = 4; i >= 0; i--) if ((d >> (i + 10)) & 1) d ^= 0x537 << i
  return ((data << 10) | d) ^ 0x5412
}

function bchVersion(ver) {
  let d = ver << 12
  for (let i = 5; i >= 0; i--) if ((d >> (i + 12)) & 1) d ^= 0x1f25 << i
  return (ver << 12) | d
}

function createBase(ver) {
  const size = ver * 4 + 17
  const mod = Array.from({ length: size }, () => new Int8Array(size).fill(-1))
  const fn = Array.from({ length: size }, () => new Uint8Array(size))
  const setFn = (r, c, v) => {
    if (r >= 0 && r < size && c >= 0 && c < size) {
      mod[r][c] = v ? 1 : 0
      fn[r][c] = 1
    }
  }
  const finder = (r0, c0) => {
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const dark = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6 &&
          (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4))
        setFn(r0 + dr, c0 + dc, dark)
      }
    }
  }
  finder(0, 0)
  finder(0, size - 7)
  finder(size - 7, 0)

  for (let i = 8; i < size - 8; i++) {
    setFn(6, i, i % 2 === 0)
    setFn(i, 6, i % 2 === 0)
  }
  setFn(size - 8, 8, true) // Dark module

  const centers = VERSIONS[ver][6]
  for (const r of centers) {
    for (const c of centers) {
      if (fn[r][c]) continue
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          setFn(r + dr, c + dc, Math.max(Math.abs(dr), Math.abs(dc)) !== 1)
        }
      }
    }
  }

  // Reserve format info cells
  for (let i = 0; i < 9; i++) {
    if (i !== 6) { fn[8][i] = 1; fn[i][8] = 1 }
  }
  for (let i = 0; i < 8; i++) {
    fn[8][size - 1 - i] = 1
    if (i < 7) fn[size - 1 - i][8] = 1
  }

  if (ver >= 7) {
    const vbits = bchVersion(ver)
    for (let i = 0; i < 18; i++) {
      const bit = (vbits >> i) & 1
      const a = Math.floor(i / 3), b = i % 3
      setFn(size - 11 + b, a, bit)
      setFn(a, size - 11 + b, bit)
    }
  }
  return { size, mod, fn }
}

const MASKS = [
  (r, c) => (r + c) % 2 === 0,
  (r) => r % 2 === 0,
  (_, c) => c % 3 === 0,
  (r, c) => (r + c) % 3 === 0,
  (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0,
  (r, c) => ((r * c) % 2) + ((r * c) % 3) === 0,
  (r, c) => (((r * c) % 2) + ((r * c) % 3)) % 2 === 0,
  (r, c) => (((r + c) % 2) + ((r * c) % 3)) % 2 === 0,
]

function placeBits(size, mod, fn, stream, maskIdx) {
  const maskFn = MASKS[maskIdx]
  let idx = 0
  let up = true
  for (let col = size - 1; col > 0; col -= 2) {
    if (col === 6) col--
    for (let i = 0; i < size; i++) {
      const r = up ? size - 1 - i : i
      for (const c of [col, col - 1]) {
        if (fn[r][c]) continue
        const bit = idx < stream.length ? (stream[idx >> 3] >> (7 - (idx & 7))) & 1 : 0
        idx++
        mod[r][c] = bit ^ (maskFn(r, c) ? 1 : 0)
      }
    }
    up = !up
  }
  const fbits = bchFormat(maskIdx)
  for (let i = 0; i < 15; i++) {
    const bit = (fbits >> i) & 1
    if (i < 6) mod[i][8] = bit
    else if (i < 8) mod[i + 1][8] = bit
    else mod[size - 15 + i][8] = bit

    if (i < 8) mod[8][size - 1 - i] = bit
    else if (i < 9) mod[8][7] = bit
    else mod[8][14 - i] = bit
  }
}

function penalty(mod) {
  const n = mod.length
  let score = 0
  const scanRuns = get => {
    for (let i = 0; i < n; i++) {
      let run = 1, prev = get(i, 0)
      for (let j = 1; j < n; j++) {
        const cur = get(i, j)
        if (cur === prev) {
          run++
          if (run === 5) score += 3
          else if (run > 5) score += 1
        } else { prev = cur; run = 1 }
      }
    }
  }
  scanRuns((r, c) => mod[r][c])
  scanRuns((c, r) => mod[r][c])
  for (let r = 0; r < n - 1; r++) {
    for (let c = 0; c < n - 1; c++) {
      const v = mod[r][c]
      if (v === mod[r][c + 1] && v === mod[r + 1][c] && v === mod[r + 1][c + 1]) score += 3
    }
  }
  return score
}

export function qrMatrix(text) {
  const { ver, codewords } = encodeBytes(text)
  const stream = interleave(ver, codewords)
  const { size, mod: base, fn } = createBase(ver)
  let bestMod = null, bestScore = Infinity
  for (let m = 0; m < 8; m++) {
    const copy = base.map(row => Int8Array.from(row))
    placeBits(size, copy, fn, stream, m)
    const p = penalty(copy)
    if (p < bestScore) { bestScore = p; bestMod = copy }
  }
  return bestMod.map(row => Array.from(row, v => v === 1))
}

export function qrSvgPath(matrix) {
  const parts = []
  for (let r = 0; r < matrix.length; r++) {
    for (let c = 0; c < matrix[r].length; c++) {
      if (matrix[r][c]) parts.push(`M${c},${r}h1v1h-1z`)
    }
  }
  return parts.join('')
}
