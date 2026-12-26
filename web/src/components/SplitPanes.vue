<template>
  <component :is="tag" ref="split" class="split" :class="{ stacked, dragging }">
    <div
      v-if="!hideFirst"
      class="split-pane"
      :style="{ flex: `0 0 ${share}%`, minWidth: stacked ? null : minWidth }"
    >
      <slot name="first" />
    </div>
    <div
      v-if="!hideFirst"
      class="divider"
      role="separator"
      tabindex="0"
      :aria-label="label"
      :aria-orientation="stacked ? 'horizontal' : 'vertical'"
      :aria-valuenow="Math.round(share)"
      :aria-valuemin="min"
      :aria-valuemax="100 - min"
      title="Drag to resize, double-click to reset"
      @pointerdown="start"
      @pointermove="drag"
      @lostpointercapture="dragging = false"
      @dblclick="resize(initial)"
      @keydown="onKey"
    />
    <div class="split-pane split-rest">
      <slot name="second" />
    </div>
  </component>
</template>

<script>
import { recall, remember } from "@/storage";

/** Two panes with a line between them that can be dragged. */
export default {
  name: "SplitPanes",
  props: {
    tag: { type: String, default: "div" },
    /** The key to remember the size under */
    name: { type: String, required: true },
    /** What the line between them changes, for screen readers */
    label: { type: String, required: true },
    /** Below each other instead of next to each other */
    stacked: { type: Boolean, default: false },
    hideFirst: { type: Boolean, default: false },
    /** How much of the space is for the first pane, in percent */
    initial: { type: Number, default: 50 },
    /** What each pane keeps, in percent */
    min: { type: Number, default: 15 },
    minWidth: { type: String, default: null }
  },
  data() {
    return {
      dragging: false,
      shares: { beside: null, stacked: null, ...recall(this.name, {}) }
    };
  },
  computed: {
    direction() {
      return this.stacked ? "stacked" : "beside";
    },
    share() {
      return this.within(this.shares[this.direction] || this.initial);
    }
  },
  watch: {
    stacked: "tellSize",
    hideFirst: "tellSize",
    share: "tellSize"
  },
  methods: {
    within(share) {
      return Math.min(Math.max(share, this.min), 100 - this.min);
    },
    resize(share) {
      this.shares[this.direction] = this.within(share);
      remember(this.name, this.shares);
    },
    start(event) {
      if (event.button) return;
      event.preventDefault(); // don't select text
      event.target.focus();
      event.target.setPointerCapture(event.pointerId);
      this.dragging = true;
    },
    drag({ clientX, clientY }) {
      if (!this.dragging) return;
      const box = this.$refs.split.getBoundingClientRect();
      this.resize(
        this.stacked
          ? ((clientY - box.top) / box.height) * 100
          : ((clientX - box.left) / box.width) * 100
      );
    },
    onKey(event) {
      const steps = this.stacked
        ? { ArrowUp: -2, ArrowDown: 2 }
        : { ArrowLeft: -2, ArrowRight: 2 };
      if (!steps[event.key]) return;
      event.preventDefault();
      this.resize(this.share + steps[event.key]);
    },
    /** The editor and the tabs only measure themselves again on this event. */
    async tellSize() {
      await this.$nextTick();
      window.dispatchEvent(new Event("resize"));
    }
  }
};
</script>

<style scoped>
.split {
  display: flex;
  min-height: 0;
}
.split.stacked {
  flex-direction: column;
}
.split-pane {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}
.split-rest {
  flex: 1;
}
.divider {
  position: relative;
  flex: 0 0 1px;
  background: #3c3c3c;
  cursor: col-resize;
  touch-action: none;
}
.stacked > .divider {
  cursor: row-resize;
}
/* Wider than it looks, so it is easy to grab */
.divider::before {
  content: "";
  position: absolute;
  z-index: 7;
  inset: 0 -7px 0 -3px;
}
.stacked > .divider::before {
  inset: -3px 0 -7px;
}
.divider::after {
  content: "";
  position: absolute;
  z-index: 7;
  inset: 0 -1px;
}
.stacked > .divider::after {
  inset: -1px 0;
}
.divider:hover::after,
.divider:focus-visible::after,
.dragging > .divider::after {
  background: #ffb74d;
}
.divider:focus-visible {
  outline: none;
}
.dragging {
  user-select: none;
}
</style>
