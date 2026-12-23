// A byte count in words for any page: `412 B`, `3.2 KB`, `1.2 MB` (1024-based, one decimal,
// `.0` dropped).
const KIB = 1024;
const MIB = KIB * KIB;

const oneDecimal = (value: number) => value.toFixed(1).replace(/\.0$/, "");

/** `412 B`, `3.2 KB`, `1.2 MB`. */
export function formatSize(bytes: number): string {
  if (bytes < KIB) return `${bytes} B`;
  if (bytes < MIB) return `${oneDecimal(bytes / KIB)} KB`;
  return `${oneDecimal(bytes / MIB)} MB`;
}
