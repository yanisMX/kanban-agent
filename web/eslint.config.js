import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

const syntax = (selector, message) => ({ selector, message });

const forbiddenSyntax = [
  syntax("JSXAttribute[name.name='dangerouslySetInnerHTML']", "dangerouslySetInnerHTML est interdit (XSS, I1)."),
  syntax("AssignmentExpression[left.property.name='innerHTML']", "L'affectation de innerHTML est interdite (XSS, I1)."),
  syntax("AssignmentExpression[left.property.name='outerHTML']", "L'affectation de outerHTML est interdite (XSS, I1)."),
  syntax("CallExpression[callee.property.name='insertAdjacentHTML']", "insertAdjacentHTML est interdit (XSS, I1)."),
  syntax("CallExpression[callee.object.name='document'][callee.property.name='write']", "document.write est interdit (XSS, I1)."),
  syntax("MemberExpression[object.name='document'][property.name='cookie']", "document.cookie est interdit (I2)."),
  syntax("Identifier[name='localStorage']", "localStorage est interdit (I2)."),
  syntax("Identifier[name='indexedDB']", "indexedDB est interdit (I2)."),
];

const sessionStorageRule = syntax(
  "Identifier[name='sessionStorage']",
  "sessionStorage est interdit hors de src/auth/pendingEmail.ts (I2).",
);

export default tseslint.config(
  { ignores: ["dist", "node_modules"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["**/*.{ts,tsx}"],
    languageOptions: { globals: { ...globals.browser } },
    plugins: { "react-hooks": reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "no-eval": "error",
      "no-new-func": "error",
      "no-implied-eval": "error",
      "no-restricted-syntax": ["error", ...forbiddenSyntax, sessionStorageRule],
      "no-restricted-imports": [
        "error",
        { patterns: [{ group: ["firebase", "firebase/*"], message: "Import statique de firebase interdit : utiliser import() (budget, I2)." }] },
      ],
    },
  },
  {
    files: ["src/auth/pendingEmail.ts"],
    rules: { "no-restricted-syntax": ["error", ...forbiddenSyntax] },
  },
);
