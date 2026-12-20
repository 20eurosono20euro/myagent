/**
 * Single place to swap the provisional brand.
 * Replace the asset in /public/brand and update these values; no component
 * imports a hard-coded logo path or product name.
 */
export const brand = {
  name: "mYagent",
  wordmark: "mYagent",
  tagline: "Agent orchestration workspace",
  versionLabel: "0.1.0-preview",
  logoUrl: "/brand/mark.svg",
  faviconUrl: "/brand/favicon.svg",
  previewLabel: "Anteprima UI",
} as const;
