// Same rules as clean_name in backend/fileops.py, so invalid names are caught before saving.
export function validName(name: string): boolean {
  const clean = name.trim();
  return clean.length > 0 && clean !== "." && clean !== ".." && !clean.startsWith(".") && !clean.endsWith(".")
    && !/[/\\:*?"<>|\u0000-\u001f]/.test(clean) && new TextEncoder().encode(clean).length <= 255;
}
