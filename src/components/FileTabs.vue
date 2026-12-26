<template>
  <div ref="list" class="files" role="tablist" aria-label="Open files">
    <div
      v-for="file in files"
      :key="file.id"
      class="file"
      :class="{ active: file.id === activeId }"
      role="presentation"
    >
      <button
        type="button"
        role="tab"
        class="file-name"
        :aria-selected="String(file.id === activeId)"
        :title="
          file.isLibrary
            ? 'Part of Mythos, read only'
            : 'Double-click to rename'
        "
        @click="$emit('show', file)"
        @dblclick="$emit('rename', file)"
      >
        <v-icon v-if="file.isLibrary" size="11" class="mr-1">fa-lock</v-icon
        >{{ pathOf(file.name) }}
      </button>
      <button
        v-if="files.length > 1"
        type="button"
        class="file-close"
        title="Close"
        :aria-label="`Close ${pathOf(file.name)}`"
        @click="$emit('close', file)"
      >
        <v-icon size="11">fa-times</v-icon>
      </button>
    </div>
  </div>
</template>

<script>
import { pathOf } from "@/editor/words.mjs";

/** A tab for every open file. The page does what the events ask for. */
export default {
  name: "FileTabs",
  props: {
    files: { type: Array, required: true }, // see files.js
    activeId: { type: Number, required: true }
  },
  watch: {
    files: "showActive",
    activeId: "showActive"
  },
  mounted() {
    this.showActive();
  },
  methods: {
    pathOf,
    async showActive() {
      await this.$nextTick();
      const tab = this.$refs.list.querySelector(".active");
      if (tab) tab.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }
};
</script>

<style scoped>
.files {
  flex: 1;
  display: flex;
  min-width: 0;
  height: 100%;
  overflow-x: auto;
  scrollbar-width: none;
}
.files::-webkit-scrollbar {
  display: none;
}
.file {
  position: relative;
  display: flex;
  flex: none;
  border-right: 1px solid #3c3c3c;
  color: #b0b0b0;
}
.file:hover,
.file.active {
  color: #fff;
}
.file.active {
  background: #2c2c2c;
}
.file.active::before {
  content: "";
  position: absolute;
  inset: 0 0 auto;
  height: 2px;
  background: #ffb74d;
}
.file-name {
  max-width: 240px;
  overflow: hidden;
  padding: 0 14px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.file-close {
  flex: none;
  width: 28px;
  margin-left: -10px;
}
.file-close .v-icon {
  opacity: 0;
}
.file:hover .file-close .v-icon,
.file.active .file-close .v-icon,
.file-close:focus-visible .v-icon {
  opacity: 1;
}
.file-close:hover {
  background: #3c3c3c;
}
</style>
