export function equityCoverage(missing: string[] | null | undefined, zh: boolean) {
  if (!missing) return '';
  const count = `${4 - missing.length}/4`;
  return missing.length ? count + (zh ? '，缺少 ' : ', missing ') + missing.join(', ') : count;
}
