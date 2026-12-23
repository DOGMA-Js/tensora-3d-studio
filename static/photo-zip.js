// The archive is never extracted to disk. Only canonical, decoded photo Files leave this module.
const MiB = 1024 ** 2
const PHOTO_LIMIT = 16 * MiB
const TOTAL_LIMIT = 12 * PHOTO_LIMIT
const types = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp' }
class PhotoZipError extends Error {
  constructor(code) { super(code); this.code = code }
}
function check(condition, code = 'damaged') {
  if (!condition) throw new PhotoZipError(code)
}

const crcTable = Uint32Array.from({ length: 256 }, (_, value) => {
  for (let i = 0; i < 8; i++) value = (value >>> 1) ^ ((value & 1) ? 0xedb88320 : 0)
  return value
})
function crc32(bytes) {
  let crc = 0xffffffff
  for (let i = 0; i < bytes.length; i++) crc = (crc >>> 8) ^ crcTable[(crc ^ bytes[i]) & 255]
  return ~crc >>> 0
}

const u16 = (view, at) => view.getUint16(at, true)
const u32 = (view, at) => view.getUint32(at, true)
const read = async (file, start, length) => new DataView(await file.slice(start, start + length).arrayBuffer())

function entryName(view, at, length, extraLength) {
  const end = at + length + extraLength
  check(end <= view.byteLength)
  check(length > 0 && length <= 1024, 'layout')
  // Never allow an extra field to supply a second path or a ZIP64 size.
  for (let p = at + length; p < end;) {
    check(p + 4 <= end)
    check(![1, 0x7075, 0x9901].includes(u16(view, p)), 'unsupported')
    p += 4 + u16(view, p + 2)
    check(p <= end)
  }
  const bytes = new Uint8Array(view.buffer, view.byteOffset + at, length)
  const name = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes)
  check(!/[\\:\x00-\x1f\x7f]/.test(name), 'layout')
  check(name.replace(/\/$/, '').split('/').every(part => part && !/[. ]$/.test(part)), 'layout')
  return name
}

async function directory(file) {
  check(file.size <= TOTAL_LIMIT + MiB, 'size')
  const tail = await read(file, Math.max(0, file.size - 65557), 65557)
  // Locate an end record whose comment terminates exactly at EOF.
  let end = tail.byteLength - 22
  while (end >= 0 && (u32(tail, end) !== 0x06054b50 || end + 22 + u16(tail, end + 20) !== tail.byteLength)) end--
  check(end >= 0, 'format')
  const count = u16(tail, end + 10), size = u32(tail, end + 12), start = u32(tail, end + 16)
  check(u32(tail, end + 4) === 0 && u16(tail, end + 8) === count, 'unsupported')
  check(count !== 65535 && size !== 0xffffffff && start !== 0xffffffff, 'unsupported')
  check(count >= 12 && count <= 15, 'layout')
  check(size <= MiB, 'size')
  check(start + size === file.size - tail.byteLength + end)
  const view = await read(file, start, size)
  const entries = []
  let p = 0, total = 0
  for (let i = 0; i < count; i++) {
    check(p + 46 <= size && u32(view, p) === 0x02014b50)
    const flags = u16(view, p + 8), method = u16(view, p + 10)
    check((method === 0 || method === 8) && !(flags & ~(method === 8 ? 0x80e : 0x808)), 'unsupported')
    check(u16(view, p + 34) === 0, 'unsupported')
    const length = u16(view, p + 28), extra = u16(view, p + 30)
    const name = entryName(view, p + 46, length, extra), dir = name.endsWith('/')
    const attrs = u32(view, p + 38), kind = attrs >>> 28
    check(!kind || kind === (dir ? 4 : 8), 'layout') // Plain Unix directories and regular files only.
    check(!(attrs & 0x408) && (dir || !(attrs & 0x10)), 'layout')
    const packed = u32(view, p + 20), bytes = u32(view, p + 24), offset = u32(view, p + 42)
    total += bytes
    check(bytes <= PHOTO_LIMIT && packed <= PHOTO_LIMIT + MiB && total <= TOTAL_LIMIT, 'size')
    check(dir ? bytes === 0 : bytes > 0, 'image')
    check(method !== 0 || packed === bytes)
    entries.push({ name, dir, method, flags, packed, bytes, offset, crc: u32(view, p + 16) })
    p += 46 + length + extra + u16(view, p + 32)
  }
  check(p === size)
  // Account for every byte before the directory, including optional data descriptors.
  entries.sort((a, b) => a.offset - b.offset)
  check(entries[0].offset === 0)
  for (const [i, entry] of entries.entries()) entry.end = entries[i + 1]?.offset ?? start
  return entries
}

function mapPhotos(entries) {
  const slots = new Set(), folders = new Set()
  let root
  for (const entry of entries) {
    if (entry.dir) {
      check(!folders.has(entry.name), 'layout')
      folders.add(entry.name)
      continue
    }
    const match = /^([^/]+\/)?(Body|Head)\/0([0-7])\.(png|jpe?g|webp)$/i.exec(entry.name)
    check(match, 'layout')
    const [, prefix = '', group, digit, extension] = match
    root ??= prefix
    const head = group.toLowerCase() === 'head', n = Number(digit)
    check(prefix === root && (!head || n % 2 === 0), 'layout')
    entry.slot = head ? 8 + n / 2 : n
    check(!slots.has(entry.slot), 'layout')
    slots.add(entry.slot)
    entry.filename = (head ? 'Head_0' : 'Body_0') + digit + '.' + extension.toLowerCase()
    entry.type = types[extension.toLowerCase()]
  }
  check(slots.size === 12, 'layout')
  for (const folder of folders) {
    check(folder === root || (folder.startsWith(root) && /^(body|head)\/$/i.test(folder.slice(root.length))), 'layout')
  }
}

async function member(file, entry) {
  const { offset, end, method, flags, crc, packed, bytes } = entry
  check(offset + 30 + packed <= end)
  const header = await read(file, offset, 30)
  check(u32(header, 0) === 0x04034b50 && u16(header, 6) === flags && u16(header, 8) === method)
  const length = u16(header, 26), extra = u16(header, 28)
  const start = offset + 30 + length + extra, stop = start + packed
  check(stop <= end)
  const path = await read(file, offset + 30, length + extra)
  check(entryName(path, 0, length, extra) === entry.name)
  const descriptor = Boolean(flags & 8)
  const fields = [crc, packed, bytes]
  fields.forEach((expected, i) => {
    const actual = u32(header, 14 + 4 * i)
    check(actual === expected || (descriptor && actual === 0))
  })
  if (descriptor) {
    const gap = end - stop
    check(gap === 12 || gap === 16)
    const info = await read(file, stop, gap)
    check(gap === 12 || u32(info, 0) === 0x08074b50)
    fields.forEach((expected, i) => check(u32(info, gap - 12 + 4 * i) === expected))
  } else check(stop === end)
  return file.slice(start, stop)
}

async function unpack(blob, entry) {
  let data
  if (entry.method === 0) data = new Uint8Array(await blob.arrayBuffer())
  else {
    let decoder
    try { decoder = new DecompressionStream('deflate-raw') }
    catch { throw new PhotoZipError('unsupported') }
    // Limit each decoder push too: one large, highly compressed input chunk can
    // fill the decoder's own queue before the first output length check runs.
    const input = new Uint8Array(await blob.arrayBuffer())
    let cursor = 0
    const source = new ReadableStream({
      pull(controller) {
        if (cursor >= input.length) return controller.close()
        controller.enqueue(input.subarray(cursor, cursor + 4096))
        cursor += 4096
      }
    })
    const reader = source.pipeThrough(decoder).getReader()
    data = new Uint8Array(entry.bytes)
    let used = 0
    try {
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        check(used + value.length <= data.length, 'size')
        data.set(value, used)
        used += value.length
      }
    } finally { await reader.cancel().catch(() => {}) }
    check(used === data.length)
  }
  check(data.length === entry.bytes && crc32(data) === entry.crc)
  return data
}

const tag = (data, i) => String.fromCharCode(data[i], data[i + 1], data[i + 2], data[i + 3])
const imageCheck = ok => check(ok, 'image')
function dimensions(w, h) {
  imageCheck(w >= 192 && h >= 192 && w <= 10000 && h <= 10000 && w * h <= 26000000)
  return [w, h]
}

function png(data, view) {
  imageCheck(view.getUint32(0) === 0x89504e47 && view.getUint32(4) === 0x0d0a1a0a)
  imageCheck(view.getUint32(8) === 13 && tag(data, 12) === 'IHDR')
  const size = dimensions(view.getUint32(16), view.getUint32(20))
  for (let p = 8; p + 12 <= data.length;) {
    const length = view.getUint32(p), kind = tag(data, p + 4)
    imageCheck(!['acTL', 'fcTL', 'fdAT'].includes(kind) && (p === 8 || kind !== 'IHDR'))
    p += length + 12
    if (kind === 'IEND') {
      imageCheck(length === 0 && p === data.length)
      return size
    }
  }
  throw new PhotoZipError('image')
}

function jpeg(data, view) {
  imageCheck(view.getUint16(0) === 0xffd8 && view.getUint16(data.length - 2) === 0xffd9)
  let size
  for (let p = 2; p + 4 <= data.length;) {
    imageCheck(data[p] === 0xff)
    while (data[p] === 0xff) p++
    const marker = data[p++]
    if (marker === 0xda) break // start of scan
    const length = view.getUint16(p)
    imageCheck(length >= 2 && p + length <= data.length)
    imageCheck(marker !== 0xe2 || tag(data, p + 2) !== 'MPF\0')
    if ([0xc0, 0xc1, 0xc2].includes(marker)) {
      imageCheck(!size && length >= 8)
      size = dimensions(view.getUint16(p + 5), view.getUint16(p + 3))
    }
    p += length
  }
  imageCheck(size)
  return size
}

function webp(data, view) {
  imageCheck(tag(data, 0) === 'RIFF' && u32(view, 4) === data.length - 8 && tag(data, 8) === 'WEBP')
  let canvas, size, p = 12
  while (p + 8 <= data.length) {
    const kind = tag(data, p), length = u32(view, p + 4)
    p += 8
    imageCheck(p + length <= data.length && kind !== 'ANIM' && kind !== 'ANMF')
    if (kind === 'VP8X') {
      imageCheck(p === 20 && length === 10 && !(data[p] & 2))
      canvas = dimensions((u32(view, p + 4) & 0xffffff) + 1, (u32(view, p + 6) >>> 8) + 1)
    } else if (kind === 'VP8L') {
      imageCheck(!size && length >= 5 && data[p] === 0x2f)
      const bits = u32(view, p + 1)
      size = dimensions((bits & 0x3fff) + 1, ((bits >>> 14) & 0x3fff) + 1)
    } else if (kind === 'VP8 ') {
      imageCheck(!size && length >= 10 && (u32(view, p + 2) >>> 8) === 0x2a019d)
      size = dimensions(u16(view, p + 6) & 0x3fff, u16(view, p + 8) & 0x3fff)
    }
    p += length + (length & 1)
  }
  imageCheck(p === data.length && size && (!canvas || canvas.every((n, i) => n === size[i])))
  return size
}

async function photo(data, { filename, type }) {
  check(typeof createImageBitmap === 'function', 'unsupported')
  try {
    // Reject oversized canvases and animations before allocating a decoded bitmap.
    const inspect = type === 'image/png' ? png : type === 'image/jpeg' ? jpeg : webp
    const [w, h] = inspect(data, new DataView(data.buffer))
    const file = new File([data], filename, { type })
    const bitmap = await createImageBitmap(file)
    try {
      // EXIF orientation can swap the two axes.
      imageCheck((bitmap.width === w && bitmap.height === h) || (bitmap.width === h && bitmap.height === w))
    } finally { bitmap.close() }
    return file
  } catch { throw new PhotoZipError('image') }
}

export async function readPhotoZip(file) {
  try {
    const entries = await directory(file)
    mapPhotos(entries)
    for (const entry of entries) entry.blob = await member(file, entry)
    const files = []
    for (const entry of entries) {
      const data = await unpack(entry.blob, entry)
      if (!entry.dir) files[entry.slot] = await photo(data, entry)
    }
    return files
  } catch (error) {
    if (error instanceof PhotoZipError) throw error
    throw new PhotoZipError('damaged')
  }
}
