module.exports = {
  outputDir: "dist",
  assetsDir: "static",
  transpileDependencies: ["vuetify"],

  devServer: {
    // yarn serve only has the page, so pass these on to Django
    proxy: { "/api": { target: "http://127.0.0.1:8000" } }
  },

  chainWebpack: config => {
    config.plugin("html").tap(([options]) => [{ ...options, title: "Mythos" }]);
    // Import these as text, for the Examples menu and the guide
    config.module
      .rule("text")
      .test(/\.(myth|md)$/)
      .type("asset/source");
  }
};
