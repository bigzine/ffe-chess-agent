import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    // ngx-chess-board importe lodash (CommonJS) par export nommé, ce que Node refuse sans passer par Vite
    server: { deps: { inline: ['ngx-chess-board'] } },
  },
});
