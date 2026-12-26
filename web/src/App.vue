<template>
  <v-app>
    <mythos></mythos>
  </v-app>
</template>

<script>
import Mythos from "./views/Mythos.vue";
export default {
  components: {
    Mythos
  }
};
</script>

<style>
/* The page fills the window, only the panes in it scroll */
html {
  overflow: hidden !important;
  color-scheme: dark;
}
.theme--dark.v-application {
  background: #1e1e1e;
}
button:focus-visible,
[tabindex]:focus-visible {
  outline: 2px solid #ffb74d;
  outline-offset: -2px;
}
</style>
