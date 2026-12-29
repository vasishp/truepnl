/**
 * Standards-compliant ISO/IEC 18004 QR Code matrix encoder (Versions 1-5, EC Level L, Byte mode).
 * Zero runtime dependencies, strict TypeScript with zero unsafe casts.
 */

interface QrVersionSpec {
  readonly version: number;
  readonly size: number;
  readonly dataCodewords: number;
  readonly ecCodewords: number;
  readonly alignCenters: readonly number[];
}

const VERSION_SPECS: readonly QrVersionSpec[] = [
  { version: 1, size: 21, dataCodewords: 19, ecCodewords: 7, alignCenters: [] },
  { version: 2, size: 25, dataCodewords: 34, ecCodewords: 10, alignCenters: [6, 18] },
  { version: 3, size: 29, dataCodewords: 55, ecCodewords: 15, alignCenters: [6, 22] },
  { version: 4, size: 33, dataCodewords: 80, ecCodewords: 20, alignCenters: [6, 26] },
  { version: 5, size: 37, dataCodewords: 108, ecCodewords: 26, alignCenters: [6, 30] },
] satisfies readonly QrVersionSpec[];

const GF_EXP: number[] = new Array<number>(512).fill(0);
const GF_LOG: number[] = new Array<number>(256).fill(0);

(function initGaloisField(): void {
  let x = 1;
  for (let i = 0; i < 255; i += 1) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if ((x & 0x100) !== 0) {
      x ^= 0x11d;
    }
  }
  for (let i = 255; i < 512; i += 1) {
    GF_EXP[i] = GF_EXP[i - 255] ?? 0;
  }
})();

function gfMul(a: number, b: number): number {
  if (a === 0 || b === 0) return 0;
  const logA = GF_LOG[a] ?? 0;
  const logB = GF_LOG[b] ?? 0;
  return GF_EXP[logA + logB] ?? 0;
}

function buildReedSolomonGenerator(degree: number): readonly number[] {
  let poly: number[] = [1];
  for (let i = 0; i < degree; i += 1) {
    const root = GF_EXP[i] ?? 1;
    const next = new Array<number>(poly.length + 1).fill(0);
    for (let j = 0; j < poly.length; j += 1) {
      const coeff = poly[j] ?? 0;
      next[j] = (next[j] ?? 0) ^ coeff;
      next[j + 1] = (next[j + 1] ?? 0) ^ gfMul(coeff, root);
    }
    poly = next;
  }
  return poly;
}

function computeReedSolomonRemainder(
  data: readonly number[],
  ecCount: number,
): readonly number[] {
  const gen = buildReedSolomonGenerator(ecCount);
  const rem = new Array<number>(ecCount).fill(0);
  for (const byte of data) {
    const factor = byte ^ (rem[0] ?? 0);
    rem.shift();
    rem.push(0);
    for (let j = 0; j < ecCount; j += 1) {
      rem[j] = (rem[j] ?? 0) ^ gfMul(gen[j + 1] ?? 0, factor);
    }
  }
  return rem;
}

function computeFormatBitsLevelL(mask: number): number {
  // EC Level L indicator = 0b01
  const data = (0b01 << 3) | (mask & 0b111);
  let rem = data << 10;
  for (let bit = 14; bit >= 10; bit -= 1) {
    if (((rem >> bit) & 1) !== 0) {
      rem ^= 0x537 << (bit - 10);
    }
  }
  return ((data << 10) | rem) ^ 0x5412;
}

function applyMaskBit(mask: number, r: number, c: number): boolean {
  switch (mask) {
    case 0:
      return (r + c) % 2 === 0;
    case 1:
      return r % 2 === 0;
    case 2:
      return c % 3 === 0;
    case 3:
      return (r + c) % 3 === 0;
    case 4:
      return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
    case 5:
      return ((r * c) % 2) + ((r * c) % 3) === 0;
    case 6:
      return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0;
    default:
      return (((r + c) % 2) + ((r * c) % 3)) % 2 === 0;
  }
}

function writeFormatModules(
  modules: boolean[][],
  isFunction: boolean[][],
  size: number,
  mask: number,
): void {
  const bits = computeFormatBitsLevelL(mask);
  const setFn = (r: number, c: number, dark: boolean): void => {
    const row = modules[r];
    const fnRow = isFunction[r];
    if (row && fnRow) {
      row[c] = dark;
      fnRow[c] = true;
    }
  };

  // Top-left copy: bit 14 (MSB) at (8,0) .. bit 0 (LSB) at (0,8), skipping timing row/col 6
  const topLeftCoords: readonly (readonly [number, number])[] = [
    [8, 0],
    [8, 1],
    [8, 2],
    [8, 3],
    [8, 4],
    [8, 5],
    [8, 7],
    [8, 8],
    [7, 8],
    [5, 8],
    [4, 8],
    [3, 8],
    [2, 8],
    [1, 8],
    [0, 8],
  ];
  for (let idx = 0; idx < 15; idx += 1) {
    const coord = topLeftCoords[idx];
    if (coord) {
      setFn(coord[0], coord[1], ((bits >>> (14 - idx)) & 1) === 1);
    }
  }

  // Split copy: bits 14..8 going up col 8 from bottom, bits 7..0 going right on row 8
  for (let idx = 0; idx < 7; idx += 1) {
    setFn(size - 1 - idx, 8, ((bits >>> (14 - idx)) & 1) === 1);
  }
  for (let idx = 7; idx < 15; idx += 1) {
    setFn(8, size - 15 + idx, ((bits >>> (14 - idx)) & 1) === 1);
  }
  setFn(size - 8, 8, true);
}

export function encodeQrMatrix(payload: string): readonly (readonly boolean[])[] {
  const utf8Bytes = Array.from(new TextEncoder().encode(payload));
  const boundedBytes = utf8Bytes.slice(0, 106);

  const spec =
    VERSION_SPECS.find((s) => boundedBytes.length + 2 <= s.dataCodewords) ??
    VERSION_SPECS[VERSION_SPECS.length - 1];
  if (!spec) {
    return [[true]];
  }

  // 1. Assemble Byte-mode bit stream
  const bits: number[] = [];
  const pushBits = (val: number, len: number): void => {
    for (let i = len - 1; i >= 0; i -= 1) {
      bits.push((val >>> i) & 1);
    }
  };

  pushBits(0b0100, 4);
  pushBits(boundedBytes.length, 8);
  for (const b of boundedBytes) {
    pushBits(b, 8);
  }

  const capacityBits = spec.dataCodewords * 8;
  const termLen = Math.min(4, capacityBits - bits.length);
  pushBits(0, termLen);
  while (bits.length % 8 !== 0) {
    bits.push(0);
  }

  const dataWords: number[] = [];
  for (let i = 0; i < bits.length; i += 8) {
    let byte = 0;
    for (let b = 0; b < 8; b += 1) {
      byte = (byte << 1) | (bits[i + b] ?? 0);
    }
    dataWords.push(byte);
  }

  let padToggle = true;
  while (dataWords.length < spec.dataCodewords) {
    dataWords.push(padToggle ? 0xec : 0x11);
    padToggle = !padToggle;
  }

  const ecWords = computeReedSolomonRemainder(dataWords, spec.ecCodewords);
  const allCodewords = [...dataWords, ...ecWords];

  // 2. Initialize grid and function patterns
  const { size } = spec;
  const modules: boolean[][] = Array.from({ length: size }, () =>
    new Array<boolean>(size).fill(false),
  );
  const isFunction: boolean[][] = Array.from({ length: size }, () =>
    new Array<boolean>(size).fill(false),
  );

  const setFunctionModule = (r: number, c: number, dark: boolean): void => {
    if (r < 0 || r >= size || c < 0 || c >= size) return;
    const row = modules[r];
    const fnRow = isFunction[r];
    if (row && fnRow) {
      row[c] = dark;
      fnRow[c] = true;
    }
  };

  const drawFinder = (topR: number, leftC: number): void => {
    for (let dr = -1; dr <= 7; dr += 1) {
      for (let dc = -1; dc <= 7; dc += 1) {
        const isSeparator = dr === -1 || dr === 7 || dc === -1 || dc === 7;
        const isOuter = dr === 0 || dr === 6 || dc === 0 || dc === 6;
        const isInner = dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4;
        setFunctionModule(topR + dr, leftC + dc, !isSeparator && (isOuter || isInner));
      }
    }
  };

  drawFinder(0, 0);
  drawFinder(0, size - 7);
  drawFinder(size - 7, 0);

  for (let i = 8; i < size - 8; i += 1) {
    const dark = i % 2 === 0;
    setFunctionModule(6, i, dark);
    setFunctionModule(i, 6, dark);
  }

  for (const ar of spec.alignCenters) {
    for (const ac of spec.alignCenters) {
      const overlapsFinder =
        (ar <= 8 && ac <= 8) ||
        (ar <= 8 && ac >= size - 9) ||
        (ar >= size - 9 && ac <= 8);
      if (overlapsFinder) continue;
      for (let dr = -2; dr <= 2; dr += 1) {
        for (let dc = -2; dc <= 2; dc += 1) {
          const dist = Math.max(Math.abs(dr), Math.abs(dc));
          setFunctionModule(ar + dr, ac + dc, dist !== 1);
        }
      }
    }
  }

  // Reserve format strips before data placement
  writeFormatModules(modules, isFunction, size, 0);

  // 3. Place data + EC bits in 2-column right-to-left zig-zag
  let bitIdx = 0;
  const totalBits = allCodewords.length * 8;
  let upward = true;

  for (let rightCol = size - 1; rightCol >= 1; rightCol -= 2) {
    if (rightCol === 6) {
      rightCol = 5;
    }
    for (let step = 0; step < size; step += 1) {
      const r = upward ? size - 1 - step : step;
      for (let dc = 0; dc < 2; dc += 1) {
        const c = rightCol - dc;
        if (c < 0) continue;
        if (isFunction[r]?.[c]) continue;
        let dark = false;
        if (bitIdx < totalBits) {
          const word = allCodewords[bitIdx >>> 3] ?? 0;
          dark = ((word >>> (7 - (bitIdx & 7))) & 1) === 1;
          bitIdx += 1;
        }
        const row = modules[r];
        if (row) {
          row[c] = dark;
        }
      }
    }
    upward = !upward;
  }

  // 4. Apply mask 0 and write final format information
  const mask = 0;
  for (let r = 0; r < size; r += 1) {
    for (let c = 0; c < size; c += 1) {
      if (!isFunction[r]?.[c] && applyMaskBit(mask, r, c)) {
        const row = modules[r];
        if (row) {
          row[c] = !row[c];
        }
      }
    }
  }
  writeFormatModules(modules, isFunction, size, mask);

  return modules;
}
