module.exports = {
  // Every browser in package.json is new enough to do without polyfills
  presets: [["@vue/cli-plugin-babel/preset", { useBuiltIns: false }]]
};
