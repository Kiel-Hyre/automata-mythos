/**
 * What a list of files shows from top to bottom: each folder with what is in
 * it, and folders before files.
 * @param {{path: string}[]} items like {path: "tools/dice.myth"}
 * @param {(folder: string) => boolean} isClosed is this one, like "tools", shut?
 * @returns {object[]} rows with depth, name, path, the folder that they are in,
 *   and for a folder isOpen and all items in it, or for a file its item
 */
export function treeRows(items, isClosed) {
  const root = { folders: new Map(), files: [], items: [] };
  for (const item of items) {
    const parts = item.path.split("/");
    const name = parts.pop();
    let inside = root;
    for (const part of parts) {
      if (!inside.folders.has(part)) {
        inside.folders.set(part, { folders: new Map(), files: [], items: [] });
      }
      inside = inside.folders.get(part);
      inside.items.push(item);
    }
    inside.files.push({ name, item });
  }

  const rows = [];
  const byName = ([a], [b]) => a.localeCompare(b);
  const add = (inside, folder, depth) => {
    for (const [name, content] of [...inside.folders].sort(byName)) {
      const path = folder ? `${folder}/${name}` : name;
      const isOpen = !isClosed(path);
      const { items } = content;
      rows.push({ kind: "folder", name, path, folder, depth, isOpen, items });
      if (isOpen) add(content, path, depth + 1);
    }
    const files = inside.files.map(file => [file.name, file]).sort(byName);
    for (const [name, { item }] of files) {
      rows.push({ kind: "file", name, path: item.path, folder, depth, item });
    }
  };
  add(root, "", 0);
  return rows;
}

/** The folders that a file is in: a/b/c.myth is in a, and in a/b. */
export const foldersOf = path =>
  [...path.matchAll(/\//g)].map(({ index }) => path.slice(0, index));
