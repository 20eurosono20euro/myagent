#!/usr/bin/env node
// Genera un SBOM CycloneDX 1.5 JSON per le dipendenze JavaScript/Node a partire
// dall'inventario licenze di pnpm.
//
// Uso:
//   pnpm -r licenses list --json > reports/node-licenses.json
//   node scripts/sbom-node.mjs reports/node-licenses.json reports/sbom-node.cdx.json
//
// Limiti noti (documentati anche nel report di license-check):
//   - non esiste un comando pnpm che traduca pnpm-lock.yaml in CycloneDX e
//     @cyclonedx/cyclonedx-npm legge package-lock.json, non pnpm-lock.yaml;
//   - l'inventario `pnpm licenses list` non espone hash, integrita' ne' grafo
//     delle dipendenze: il SBOM elenca componenti (nome, versione, purl,
//     licenza) ma NON la sezione `dependencies` ne' gli hash;
//   - include le dipendenze di sviluppo installate nel workspace (e' un
//     inventario dell'albero installato, non delle sole dipendenze runtime).

import { readFileSync } from 'node:fs';
import { cycloneDxLicense, newSerialNumber, npmPurl, readJson, timestamp, tool, writeJson } from './sbom-lib.mjs';

const [inputPath, outputPath] = process.argv.slice(2);
if (!inputPath || !outputPath) {
  console.error('Uso: node scripts/sbom-node.mjs <node-licenses.json> <sbom-node.cdx.json>');
  process.exit(2);
}

function readRootPackage() {
  try {
    const pkg = JSON.parse(readFileSync('package.json', 'utf8'));
    if (pkg && typeof pkg.name === 'string' && typeof pkg.version === 'string') {
      return { name: pkg.name, version: pkg.version };
    }
  } catch {
    // workspace non standard: si usa un componente radice generico
  }
  return { name: 'myagent', version: '0.0.0' };
}

let inventory;
try {
  inventory = readJson(inputPath, 'inventario licenze Node');
} catch (err) {
  console.error(err instanceof Error ? err.message : String(err));
  process.exit(2);
}
if (!inventory || typeof inventory !== 'object' || Array.isArray(inventory)) {
  console.error(
    `sbom-node: ${inputPath} non e' un oggetto JSON licenza -> pacchetti (pnpm licenses list --json). ` +
      'Se pnpm ha stampato "No licenses in packages found", mancano le dipendenze installate (pnpm install --frozen-lockfile).',
  );
  process.exit(2);
}

const root = readRootPackage();
const rootPurl = npmPurl(root.name, root.version);
const componentsByRef = new Map();

for (const [licenseKey, packages] of Object.entries(inventory)) {
  if (!Array.isArray(packages)) continue;
  for (const pkg of packages) {
    if (!pkg || typeof pkg.name !== 'string') continue;
    const versions =
      Array.isArray(pkg.versions) && pkg.versions.length > 0
        ? pkg.versions
        : [typeof pkg.version === 'string' ? pkg.version : '0.0.0'];
    const license = cycloneDxLicense(pkg.license ?? licenseKey);
    for (const version of versions) {
      const purl = npmPurl(pkg.name, version);
      if (componentsByRef.has(purl)) continue;
      const component = {
        type: 'library',
        'bom-ref': purl,
        name: pkg.name,
        version,
        purl,
      };
      if (license) component.licenses = [license];
      if (typeof pkg.description === 'string' && pkg.description.trim()) {
        component.description = pkg.description.trim();
      }
      if (typeof pkg.homepage === 'string' && /^https?:\/\//.test(pkg.homepage)) {
        component.externalReferences = [{ type: 'website', url: pkg.homepage }];
      }
      componentsByRef.set(purl, component);
    }
  }
}

const components = [...componentsByRef.values()].sort((a, b) =>
  a.name === b.name ? a.version.localeCompare(b.version) : a.name.localeCompare(b.name),
);

const bom = {
  bomFormat: 'CycloneDX',
  specVersion: '1.5',
  serialNumber: newSerialNumber(),
  version: 1,
  metadata: {
    timestamp: timestamp(),
    tools: [tool('sbom-node.mjs')],
    component: {
      type: 'application',
      'bom-ref': rootPurl,
      name: root.name,
      version: root.version,
      purl: rootPurl,
      licenses: [{ license: { id: 'Apache-2.0' } }],
    },
  },
  components,
};

try {
  writeJson(outputPath, bom);
} catch (err) {
  console.error(`sbom-node: scrittura di ${outputPath} fallita: ${err instanceof Error ? err.message : String(err)}`);
  process.exit(1);
}

console.log(`SBOM Node: ${outputPath} (${components.length} componenti)`);
