import type { CSSProperties } from "react";

/** Sets the shared --tint custom property used by avatars and nodes. */
export function tintStyle(tint: string): CSSProperties {
  return { "--tint": tint } as CSSProperties;
}
