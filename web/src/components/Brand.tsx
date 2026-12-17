/**
 * Geometric M + timeline cut brand emblem for MeldCut.
 */
export function BrandSymbol({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" fill="none" aria-hidden="true">
      <path
        d="M12 48V14H20.5L32 31L43.5 14H52V24.5L43.5 30.5V26L32 42.5L20.5 26V48H12Z"
        fill="currentColor"
      />
      <path d="M43.5 35L52 29V48H43.5V35Z" fill="currentColor" opacity="0.72" />
      <rect x="12" y="52" width="40" height="4" rx="2" fill="currentColor" />
    </svg>
  );
}
