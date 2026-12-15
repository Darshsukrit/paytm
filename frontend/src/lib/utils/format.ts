export function formatPaiseToInr(paise: number): string {
  const inr = paise / 100;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(inr);
}

export function formatUtcTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

export function truncateHash(hash: string, prefix = 8, suffix = 6): string {
  if (!hash || hash.length <= prefix + suffix + 3) {
    return hash;
  }
  return `${hash.slice(0, prefix)}...${hash.slice(-suffix)}`;
}
