// Stylesheets are handled by webpack (style-loader + css-loader); let TypeScript
// accept their side-effect imports (checked by default since TypeScript 6).
declare module "*.css";
