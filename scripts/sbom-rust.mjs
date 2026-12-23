#!/usr/bin/env node
// Genera un SBOM CycloneDX 1.5 JSON per il guscio Tauri a partire da
// `cargo metadata`.
//
// Uso:
//   cargo metadata --manifest-path apps/desktop/src-tauri/Cargo.toml \
//     --format-version 1 --locked > reports/rust-metadata.json
//   node scripts/sbom-rust.mjs reports/rust-metadata.json reports/sbom-rust.cdx.json
//
// Il SBOM include componenti (nome, versione, purl, licenza, sorgente) e il
// grafo delle dipendenze risolte (`dependencies`), ma non hash dei sorgenti:
// cargo metadata non li espone. Le licenze sono le espressioni SPDX dichiarate
// in Cargo.toml (le vecchie forme con "/" vengono normalizzate in "OR").

import {
  cargoPurl,
  cycloneDxLicense,
  newSerialNumber,
  readJson,
  timestamp,
  toSpdxExpression,
  tool,
  writeJson,
} from './sbom-lib.mjs';

const [inputPath, outputPath] = process.argv.slice(2);
if (!inputPath || !outputPath) {
  console.error('Uso: node scripts/sbom-rust.mjs <rust-metadata.json> <sbom-rust.cdx.json>');
  process.exit(2);
}

let metadata;
try {
  metadata = readJson(inputPath, 'cargo metadata');
} catch (err) {
  console.error(err instanceof Error ? err.message : String(err));
  process.exit(2);
}
if (!metadata || !Array.isArray(metadata.packages)) {
  console.error(`sbom-rust: ${inputPath} non sembra l'output di cargo metadata --format-version 1 (manca packages).`);
  process.exit(2);
}

const packagesById = new Map(metadata.packages.map((pkg) => [pkg.id, pkg]));
const rootId = metadata.resolve?.root ?? metadata.resolve?.nodes?.find((node) => node.id === metadata.workspace_members?.[0])?.id;
const rootPackage = (rootId && packagesById.get(rootId)) || metadata.packages.find((pkg) => metadata.workspace_members?.includes(pkg.id));
if (!rootPackage) {
  console.error('sbom-rust: impossibile determinare il pacchetto radice (resolve.root/workspace_members).');
  process.exit(2);
}
const rootPurl = cargoPurl(rootPackage.name, rootPackage.version);

function toComponent(pkg) {
  const purl = cargoPurl(pkg.name, pkg.version);
  const component = {
    type: pkg.name === rootPackage.name ? 'application' : 'library',
    'bom-ref': purl,
    name: pkg.name,
    version: pkg.version,
    purl,
  };
  const license = cycloneDxLicense(pkg.license);
  if (license) {
    component.licenses = [license];
  } else if (pkg.license_file) {
    component.licenses = [{ license: { name: `LicenseRef-file: ${pkg.license_file}` } }];
  }
  if (pkg.description) component.description = pkg.description;
  const refs = [];
  for (const [type, url] of [
    ['website', pkg.homepage],
    ['vcs', pkg.repository],
  ]) {
    if (typeof url === 'string' && /^https?:\/\//.test(url)) refs.push({ type, url });
  }
  if (refs.length > 0) component.externalReferences = refs;
  if (pkg.source) {
    component.properties = [{ name: 'cargo:source', value: String(pkg.source) }];
  }
  return component;
}

const rootComponent = toComponent(rootPackage);
rootComponent.type = 'application';

const components = metadata.packages
  .filter((pkg) => pkg.id !== rootPackage.id)
  .map(toComponent)
  .sort((a, b) => (a.name === b.name ? a.version.localeCompare(b.version) : a.name.localeCompare(b.name)));

const dependencies = [];
const nodes = Array.isArray(metadata.resolve?.nodes) ? metadata.resolve.nodes : [];
if (nodes.length > 0) {
  const nodesById = new Map(nodes.map((node) => [node.id, node]));
  const dependsOn = (node) => {
    const refs = new Set();
    for (const dep of node?.deps ?? []) {
      const pkg = packagesById.get(dep.pkg);
      if (pkg) refs.add(cargoPurl(pkg.name, pkg.version));
    }
    return [...refs].sort();
  };
  const rootNode = nodesById.get(rootPackage.id);
  if (rootNode) dependencies.push({ ref: rootPurl, dependsOn: dependsOn(rootNode) });
  for (const node of nodes) {
    if (node.id === rootPackage.id) continue;
    const pkg = packagesById.get(node.id);
    if (pkg) dependencies.push({ ref: cargoPurl(pkg.name, pkg.version), dependsOn: dependsOn(node) });
  }
}

const bom = {
  bomFormat: 'CycloneDX',
  specVersion: '1.5',
  serialNumber: newSerialNumber(),
  version: 1,
  metadata: {
    timestamp: timestamp(),
    tools: [tool('sbom-rust.mjs')],
    component: rootComponent,
  },
  components,
  ...(dependencies.length > 0 ? { dependencies } : {}),
};

try {
  writeJson(outputPath, bom);
} catch (err) {
  console.error(`sbom-rust: scrittura di ${outputPath} fallita: ${err instanceof Error ? err.message : String(err)}`);
  process.exit(1);
}

// Controllo di sanita' sulle licenze: le espressioni non SPDX restano come
// license.name nel SBOM, ma vengono segnalate per il report.
const nonSpdx = metadata.packages.filter(
  (pkg) => typeof pkg.license === 'string' && pkg.license.trim() && !toSpdxExpression(pkg.license),
);
if (nonSpdx.length > 0) {
  console.warn(
    `sbom-rust: ${nonSpdx.length} pacchetti con licenza non-SPDX emessa come nome testuale: ` +
      nonSpdx.map((pkg) => `${pkg.name}@${pkg.version} (${pkg.license})`).join(', '),
  );
}

console.log(`SBOM Rust: ${outputPath} (${components.length} componenti, ${dependencies.length} relazioni)`);
