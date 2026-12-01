import { test } from 'node:test'
import assert from 'node:assert/strict'
import { qrMatrix, qrSvgPath } from '../src/qr.js'

test('qrMatrix produces a valid square QR matrix with finder patterns', () => {
  const m = qrMatrix('https://router.example.org:8443/q2Vw8RtYb4mNc7Xz1LpK5sJd')
  assert.equal(m.length, m[0].length)
  assert(m.length >= 21 && (m.length - 17) % 4 === 0)
  // Top-left finder pattern 7x7 corners are dark
  assert.equal(m[0][0], true)
  assert.equal(m[0][6], true)
  assert.equal(m[6][0], true)
  assert.equal(m[1][1], false)
  assert.equal(m[3][3], true)
  assert(qrSvgPath(m).includes('M0,0h1v1h-1z'))
})
