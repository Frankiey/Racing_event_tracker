import { defineConfig } from 'astro/config';
import tailwindcss from '@tailwindcss/vite';
import { sampleGoldPlugin } from './tests/fixtures/sample-gold.mjs';

// E2E only: sample events instead of data/gold, in its own outDir so it can't be deployed.
const sample = process.env.SAMPLE_DATA === '1';

export default defineConfig({
  site: 'https://frankiey.github.io',
  base: '/Racing_event_tracker',
  vite: {
    plugins: [tailwindcss(), ...(sample ? [sampleGoldPlugin()] : [])],
    optimizeDeps: {
      include: ['d3-geo', 'd3-drag', 'd3-selection', 'd3-timer', 'topojson-client'],
    },
  },
  output: 'static',
  outDir: sample ? './dist-sample' : './dist',
});
