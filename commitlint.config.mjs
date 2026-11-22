export default {
  extends: ["./frontend/node_modules/@commitlint/config-conventional"],
  rules: {
    "type-enum": [
      2,
      "always",
      [
        "feat",
        "fix",
        "chore",
        "docs",
        "test",
        "refactor",
        "perf",
        "ci",
        "build",
        "revert",
      ],
    ],
  },
};
