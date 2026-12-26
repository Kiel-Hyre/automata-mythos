<template>
  <div class="guide">
    <nav class="guide-nav" aria-label="Guide">
      <button
        v-for="{ name, title } in documents"
        :key="name"
        type="button"
        :class="{ active: name === document }"
        :aria-current="name === document ? 'page' : null"
        @click="$emit('go', name, '')"
        v-text="title"
      />
    </nav>
    <article ref="text" class="guide-text" tabindex="0" @click="follow">
      <template v-for="(part, index) in parts">
        <div v-if="part.code" :key="`${document} ${index}`" class="guide-code">
          <pre v-colored="part.code" class="cm-s-mbo" />
          <button
            v-if="part.program"
            type="button"
            :aria-label="`Open ${pathOf(part.name)} in the editor`"
            @click="open(part)"
          >
            Open in editor
          </button>
        </div>
        <!-- Our own documents, nothing in them comes from a visitor -->
        <!-- eslint-disable-next-line vue/no-v-html -->
        <div v-else :key="`${document} ${index}`" v-html="part.html" />
      </template>
    </article>
  </div>
</template>

<script>
import { CodeMirror } from "vue-codemirror";
import "codemirror/addon/runmode/runmode";

import { pathOf } from "@/editor/words.mjs";
import { headingId, readDocument } from "@/guide";

export default {
  directives: {
    colored(element, { value, oldValue }) {
      if (value !== oldValue) CodeMirror.runMode(value, "mythos", element);
    }
  },
  props: {
    documents: { type: Array, required: true },
    document: { type: String, required: true },
    section: { type: String, default: "" }
  },
  computed: {
    parts() {
      return Object.freeze(readDocument(this.document));
    }
  },
  mounted() {
    this.scroll();
  },
  methods: {
    pathOf,
    /** Go to the section, or to the start. */
    async scroll() {
      await this.$nextTick();
      const { text } = this.$refs;
      const heading =
        this.section && text.querySelector(`#${headingId(this.section)}`);
      text.scrollTop = heading ? heading.offsetTop - 12 : 0;
    },
    /** Links between the documents stay here, the others get their own tab. */
    follow(event) {
      const link = event.target.closest("a");
      if (!link) return;
      const [, name, section] =
        link.getAttribute("href").match(/^(?:(\w+)\.md)?(?:#(.*))?$/) || [];
      if (!name && !section) {
        link.target = "_blank";
        link.rel = "noopener";
        return;
      }
      event.preventDefault();
      this.$emit("go", name || this.document, section || "");
    },
    open({ name, program }) {
      const named = this.parts.filter(part => part.program);
      // The files of this document, for when the program needs them
      const files = new Map(named.map(part => [part.name, part.program]));
      this.$emit("open", name, files.set(name, program));
    }
  }
};
</script>

<style>
.guide {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.guide-nav {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 8px 12px 0;
}
.guide-nav button {
  padding: 4px 10px;
  border-radius: 4px;
  color: #b0b0b0;
  font-size: 0.875rem;
}
.guide-nav button:hover {
  background: #2c2c2c;
}
.guide-nav button.active {
  background: #3c3c3c;
  color: #fff;
}
.guide-text {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 12px 24px 40px;
  color: #ddd;
  line-height: 1.6;
}
.guide-text > * {
  max-width: 44rem;
}
.guide-text h1,
.guide-text h2,
.guide-text h3 {
  color: #fff;
  line-height: 1.3;
}
.guide-text h1 {
  margin-bottom: 12px;
  font-size: 1.5rem;
}
.guide-text h2 {
  margin: 32px 0 8px;
  font-size: 1.2rem;
}
.guide-text h3 {
  margin: 24px 0 8px;
  font-size: 1rem;
}
.guide-text ul,
.guide-text ol,
.guide-text p {
  margin-bottom: 12px;
}
.guide-text a {
  color: #ffb74d;
}
.v-application .guide-text code {
  padding: 1px 4px;
  background: #2c2c2c;
  color: #ffe0b2;
  font: 0.875em "Fira Mono", monospace;
}
.guide-text pre,
.v-application .guide-text pre code {
  color: #eee;
  font: 0.875rem/1.6 "Fira Mono", monospace;
}
.v-application .guide-text pre code {
  padding: 0;
}
.guide-text pre {
  overflow: auto;
  margin-bottom: 12px;
  padding: 10px 14px;
  border-radius: 4px;
  background: #2c2c2c;
}
.guide-text table {
  display: block;
  overflow: auto;
  margin-bottom: 12px;
  border-collapse: collapse;
}
.guide-text th,
.guide-text td {
  padding: 4px 12px 4px 0;
  border-bottom: 1px solid #3c3c3c;
  text-align: left;
  vertical-align: top;
}
.guide-code {
  margin-bottom: 16px;
  border-radius: 4px;
  background: #2c2c2c;
}
.guide-code pre {
  margin: 0;
}
.guide-code button {
  margin: 0 0 8px 10px;
  padding: 2px 8px;
  border: 1px solid #6b6b6b;
  border-radius: 4px;
  font-size: 0.8125rem;
}
.guide-code button:hover {
  border-color: #ffb74d;
  color: #ffb74d;
}
</style>
