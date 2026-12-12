// Adapter für xatlas-wasm. Nur Zahlen über stdin, kein Zugriff auf Projektdateien.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const { default: create } = await import(pathToFileURL(process.argv[2]).href);
const input = JSON.parse(readFileSync(0, 'utf8'));
const xatlas = await create({ print: console.error, printErr: console.error });
const atlas = xatlas.createAtlas();
try {
  const positions = Float32Array.from(input.vertices.flat());
  const indices = Uint32Array.from(input.triangles.flat());
  if (!positions.every(Number.isFinite)) throw new Error('Ungültige Koordinaten');
  const status = atlas.addMesh({ positions, indices });
  if (status !== xatlas.AddMeshError.Success) throw new Error(xatlas.addMeshErrorString(status));
  atlas.generate();
  if (atlas.atlasCount !== 1) throw new Error('Genau ein UV-Atlas erforderlich');
  const mesh = atlas.getMesh(0);
  if (mesh.indices.length !== indices.length ||
      !mesh.indices.every((v, i) => mesh.vertices[v].xref === indices[i])) {
    throw new Error('Geänderte Dreieckszuteilung');
  }
  const uv = mesh.vertices.map(({ uv, atlasIndex }) => {
    if (atlasIndex !== 0) throw new Error('UV-Insel fehlt');
    return [uv[0] / atlas.width, uv[1] / atlas.height];
  });
  process.stdout.write(JSON.stringify({ uv, indices: Array.from(mesh.indices) }));
} finally {
  atlas.destroy();
}
