/** Where each Dataset-menu choice opens: a table dataset's review queue, or the governed text populations. */
export const datasetHref = (key: string) => `?dataset=${encodeURIComponent(key)}`;
export const planHref = (caseId: string) => `?plan=${encodeURIComponent(caseId)}`;
