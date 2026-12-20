import { brand } from "../config/brand";

interface BrandMarkProps {
  size?: number;
  className?: string;
}

/** Swapping /brand/mark.svg changes every mark in the product. */
export function BrandMark({ size = 40, className }: BrandMarkProps) {
  return (
    <img
      className={className}
      src={brand.logoUrl}
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      draggable={false}
    />
  );
}
