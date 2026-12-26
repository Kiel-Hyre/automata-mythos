<template>
  <nav class="project" aria-label="Files">
    <div class="project-bar">
      <h2>Files</h2>
      <button
        type="button"
        class="project-action"
        title="New file"
        aria-label="New file"
        @click="$emit('new', '')"
      >
        <v-icon size="13">fa-plus</v-icon>
      </button>
    </div>
    <template v-for="group in groups">
      <h2
        v-if="group.title"
        :key="group.title"
        class="project-title"
        :title="group.about"
      >
        {{ group.title }}
      </h2>
      <!-- A file that is dropped next to the folders goes out of its folder -->
      <ul
        :key="`${group.title} files`"
        class="project-files"
        :class="{ drop: group.isOwn && dropFolder === '' }"
        @dragover="group.isOwn && dragOver($event, '')"
        @dragleave="dropFolder = null"
        @drop.prevent="drop('')"
      >
        <li
          v-for="row in group.rows"
          :key="`${row.kind} ${row.path}`"
          class="project-file"
          :class="{
            active: row.item && row.item.file && row.item.file.id === activeId,
            drop:
              row.kind === 'folder' && group.isOwn && dropFolder === row.path
          }"
          :draggable="String(group.isOwn && row.kind === 'file')"
          @dragstart="drag($event, row)"
          @dragend="dragged = dropFolder = null"
          @dragover="group.isOwn && dragOver($event, folderAt(row))"
          @drop.prevent.stop="drop(folderAt(row))"
        >
          <button
            type="button"
            class="project-name"
            :style="{ paddingLeft: `${16 + row.depth * 14}px` }"
            :title="row.path"
            v-bind="
              row.kind === 'folder'
                ? { 'aria-expanded': String(row.isOpen) }
                : {
                    'aria-current':
                      row.item.file && row.item.file.id === activeId
                        ? 'true'
                        : null
                  }
            "
            @click="press(group, row)"
          >
            <v-icon
              size="11"
              class="project-icon"
              :title="
                icon(row) === 'fa-play' ? 'Has an OLYMPUS, so it can run' : ''
              "
            >
              {{ icon(row) }}
            </v-icon>
            {{ row.name }}
          </button>
          <template v-if="group.isOwn">
            <button
              v-if="row.kind === 'folder'"
              type="button"
              class="project-action"
              title="New file in this folder"
              :aria-label="`New file in ${row.path}`"
              @click="$emit('new', row.path)"
            >
              <v-icon size="11">fa-plus</v-icon>
            </button>
            <button
              type="button"
              class="project-action"
              title="Rename"
              :aria-label="`Rename ${row.path}`"
              @click="
                row.kind === 'folder'
                  ? $emit('rename-folder', row.path)
                  : $emit('rename', row.item.file)
              "
            >
              <v-icon size="11">fa-pen</v-icon>
            </button>
            <button
              type="button"
              class="project-action"
              title="Delete"
              :aria-label="`Delete ${row.path}`"
              @click="
                row.kind === 'folder'
                  ? $emit('delete-folder', row.path)
                  : $emit('delete', row.item.file)
              "
            >
              <v-icon size="11">fa-trash</v-icon>
            </button>
          </template>
        </li>
      </ul>
    </template>
  </nav>
</template>

<script>
import { hasOlympus, pathOf } from "@/editor/words.mjs";
import { recall, remember } from "@/storage";
import { foldersOf, treeRows } from "@/tree.mjs";

const CLOSED = "closed-folders";

/** Every file of the project. The page does what the events ask for. */
export default {
  name: "FileList",
  props: {
    files: { type: Array, required: true }, // see files.js
    activeId: { type: Number, required: true },
    saved: { type: Array, required: true } // names of files for std.files
  },
  data: () => ({
    // The folders that are shut, like "Library/std". You don't need that one often
    closed: recall(CLOSED, ["Library/std"]),
    dragged: null, // the file that someone holds
    dropFolder: null // where it would go, "" for outside of every folder
  }),
  computed: {
    groups() {
      const items = this.files.map(file => ({ path: pathOf(file.name), file }));
      const saved = this.saved.map(path => ({ path }));
      return [
        { title: "", isOwn: true, items: this.ownOf(items) },
        {
          title: "Saved by programs",
          about: "Programs read and write these with std.files",
          items: saved
        },
        {
          title: "Library",
          about: "These come with Mythos, for SUMMON",
          items: items.filter(({ file }) => file.isLibrary)
        }
      ]
        .filter(({ isOwn, items }) => isOwn || items.length)
        .map(group => ({
          ...group,
          rows: treeRows(group.items, folder =>
            this.closed.includes(`${group.title}/${folder}`)
          )
        }));
    }
  },
  watch: {
    /** The file in front is never hidden in a folder that is shut. */
    activeId: {
      immediate: true,
      handler() {
        const file = this.files.find(({ id }) => id === this.activeId);
        const title = file.isLibrary ? "Library" : "";
        const around = foldersOf(pathOf(file.name)).map(
          folder => `${title}/${folder}`
        );
        this.closed = this.closed.filter(folder => !around.includes(folder));
      }
    },
    closed: closed => remember(CLOSED, closed)
  },
  methods: {
    ownOf: items => items.filter(({ file }) => !file.isLibrary),
    icon({ kind, isOpen, item }) {
      if (kind === "folder")
        return isOpen ? "fa-chevron-down" : "fa-chevron-right";
      if (!item.file) return "fa-file-alt";
      if (item.file.isLibrary) return "fa-lock";
      return hasOlympus(item.file.code) ? "fa-play" : "fa-file";
    },
    press({ title }, { kind, path, isOpen, item }) {
      const folder = `${title}/${path}`;
      if (kind === "file") {
        if (item.file) this.$emit("show", item.file);
        else this.$emit("show-saved", path);
      } else if (isOpen) this.closed.push(folder);
      else this.closed = this.closed.filter(other => other !== folder);
    },

    // Drag a file to another folder

    folderAt: ({ kind, path, folder }) => (kind === "folder" ? path : folder),
    drag(event, { item, path }) {
      this.dragged = item.file;
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", path);
    },
    dragOver(event, folder) {
      event.stopPropagation();
      if (!this.dragged) return;
      const [from = ""] = foldersOf(pathOf(this.dragged.name)).slice(-1);
      this.dropFolder = from === folder ? null : folder;
      if (from !== folder) event.preventDefault(); // which means that it can
    },
    drop(folder) {
      const file = this.dragged;
      const isMoved = file && this.dropFolder === folder;
      this.dragged = this.dropFolder = null;
      if (isMoved) this.$emit("move", file, folder);
    }
  }
};
</script>

<style scoped>
.project {
  flex: 1;
  overflow: auto;
}
.project-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 40px;
  padding: 0 6px 0 16px;
}
.project h2 {
  color: #b0b0b0;
  font-size: 0.8125rem;
  font-weight: 500;
}
.project-title {
  padding: 16px 16px 6px;
}
.project-files {
  padding: 0;
  list-style: none;
}
.project-file {
  display: flex;
  height: 30px;
  padding-right: 6px;
  color: #ccc;
  font-size: 0.875rem;
}
.project-file:hover,
.project-file.active {
  background: #2c2c2c;
  color: #fff;
}
.drop {
  box-shadow: inset 0 0 0 1px #ffb74d;
}
.project-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.project-icon {
  width: 14px;
  margin-right: 6px;
}
.project-action {
  flex: none;
  width: 26px;
  height: 30px;
}
.project-action:hover {
  background: #3c3c3c;
}
/* Those of a file only show on the file that is pointed at */
.project-file .project-action {
  width: 0;
  overflow: hidden;
}
.project-file:hover .project-action,
.project-file:focus-within .project-action {
  width: 26px;
}
@media (hover: none) {
  .project-file.active .project-action {
    width: 26px;
  }
}
</style>
