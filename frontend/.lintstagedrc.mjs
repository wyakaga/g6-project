const config = {
  "*.{ts,tsx}": [
    "eslint --max-warnings 0 --no-warn-ignored",
    () => "tsc --noEmit",
  ],
};

export default config;
