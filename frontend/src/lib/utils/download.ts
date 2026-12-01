/** Saves a blob as a file in the browser's downloads. */
export function downloadBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  link.remove()
  // Let the download start before the URL goes away
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** A file name from a title (characters file systems refuse are dropped). */
export function fileNameFrom(title: string | null | undefined, extension: string): string {
  const name = (title ?? '').replace(/[\\/:*?"<>|\r\n]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 80)
  return `${name || 'note'}.${extension}`
}
