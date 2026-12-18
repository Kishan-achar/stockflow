import js from "@eslint/js";
import react from "eslint-plugin-react";
import hooks from "eslint-plugin-react-hooks";
import globals from "globals";

export default [
  js.configs.recommended,
  {
    files: ["src/**/*.{js,jsx}"],
    languageOptions: { globals: globals.browser, parserOptions: { ecmaFeatures: { jsx: true } }, sourceType: "module" },
    plugins: { react, "react-hooks": hooks },
    settings: { react: { version: "detect" } },
    rules: { ...react.configs.recommended.rules, ...hooks.configs.recommended.rules, "react/prop-types": "off", "react/react-in-jsx-scope": "off" },
  },
];
