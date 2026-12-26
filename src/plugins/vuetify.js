import Vue from "vue";
import Vuetify from "vuetify/lib/framework";

Vue.use(Vuetify);

export default new Vuetify({
  theme: {
    dark: true,
    themes: {
      dark: {
        primary: "#ffb74d",
        error: "#ff8a80",
        success: "#81c784",
        warning: "#ffd54f"
      }
    }
  },
  icons: {
    iconfont: "fa"
  }
});
