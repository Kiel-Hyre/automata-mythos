<template>
  <nav class="project" aria-label="Files">
    <div class="project-bar">
      <h2>Files</h2>
      <button
        type="button"
        class="project-action"
        title="New file"
        aria-label="New file"
        @click="$emit('new')"
      >
        <v-icon size="13">fa-plus</v-icon>
      </button>
    </div>
    <template v-for="group in groups">
      <h2 v-if="group.title" :key="group.title" class="project-title">
        {{ group.title }}
      </h2>
      <ul :key="`${group.title} files`" class="project-files">
        <li
          v-for="file in group.files"
          :key="file.id"
          class="project-file"
          :class="{ active: file.id === activeId }"
        >
          <button
            type="button"
            class="project-name"
            :aria-current="file.id === activeId ? 'true' : null"
            @click="$emit('show', file)"
          >
            <v-icon
              size="11"
              class="project-icon"
              :title="
                hasOlympus(file.code) ? 'Has an OLYMPUS, so it can run' : ''
              "
            >
              {{ icon(file) }}
            </v-icon>
            {{ file.name }}.myth
          </button>
          <template v-if="!file.isLibrary">
            <button
              type="button"
              class="project-action"
              title="Rename"
              :aria-label="`Rename ${file.name}.myth`"
              @click="$emit('rename', file)"
            >
              <v-icon size="11">fa-pen</v-icon>
            </button>
            <button
              type="button"
              class="project-action"
              title="Delete"
              :aria-label="`Delete ${file.name}.myth`"
              @click="$emit('delete', file)"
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
import { hasOlympus } from "@/editor/words.mjs";

/** Every file of the project. The page does what the events ask for. */
export default {
  name: "FileList",
  props: {
    files: { type: Array, required: true }, // see files.js
    activeId: { type: Number, required: true }
  },
  computed: {
    groups() {
      const sorted = [...this.files].sort((a, b) =>
        a.name.localeCompare(b.name)
      );
      return [
        { title: "", files: sorted.filter(file => !file.isLibrary) },
        { title: "Library", files: sorted.filter(file => file.isLibrary) }
      ];
    }
  },
  methods: {
    hasOlympus,
    icon({ code, isLibrary }) {
      if (isLibrary) return "fa-lock";
      return hasOlympus(code) ? "fa-play" : "fa-file";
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
.project-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  padding-left: 16px;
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
