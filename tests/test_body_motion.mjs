import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {decodeBodyClip} from '../static/body-motion.js';

const library = new URL('../presets/body-motion/', import.meta.url);
const bytes = id => {
  const buffer = readFileSync(new URL(id + '.bin', library));
  return buffer.buffer.slice(buffer.byteOffset, buffer.byteOffset + buffer.length);
};

test('every bundled clip decodes with its declared duration', () => {
  const catalog = JSON.parse(readFileSync(new URL('catalog.json', library), 'utf8'));
  for (const {variants} of catalog.groups) {
    for (const {id, duration} of variants) {
      const clip = decodeBodyClip(bytes(id));
      assert.ok(Math.abs(clip.duration - duration) < 0.001, id);
    }
  }
});

test('invalid clip header, root coordinates and joint rotations are rejected', () => {
  const clip = bytes('rw000');
  assert.throws(() => decodeBodyClip(clip.slice(0,-4)));
  const view = new DataView(clip);
  for (const [offset,value] of [[0,0], [8,0], [12,0], [16,NaN], [28,Infinity]]) {
    const copy = clip.slice(0);
    new DataView(copy).setFloat32(offset,value,true);
    assert.throws(() => decodeBodyClip(copy));
  }
  assert.equal(view.getUint32(12,true),64);
});
