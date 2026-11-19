export function failureMetadata(error) {
  const text = String(error?.errorMessage ?? error?.message ?? '');
  let category = 'unclassified-upstream-failure';
  if (/Read-only credential|credential.*refresh|OAuth.*refresh/i.test(text)) category = 'credential-refresh-blocked';
  else if (/fetch failed|ECONN|ENOTFOUND|network|connect|TLS|certificate/i.test(text)) category = 'transport-failed';
  else if (/rate.limit|quota|usage.limit|429/i.test(text)) category = 'rate-or-quota-limit';
  else if (/unauthorized|invalid.*token|authentication|401|403/i.test(text)) category = 'authentication-rejected';
  else if (/abort|timeout/i.test(text)) category = 'timeout-or-abort';
  else if (/unsupported|not supported|invalid.*(parameter|model|schema)/i.test(text)) category = 'upstream-contract-rejected';
  const stopReason = ['error', 'aborted', 'length', 'pending'].includes(error?.stopReason) ? error.stopReason : undefined;
  return { category, ...(stopReason ? { stopReason } : {}) };
}
