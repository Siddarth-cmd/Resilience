import {defineConfig} from 'vitest/config'
export default defineConfig({test:{environment:'jsdom',include:['tests/**/*.test.tsx'],coverage:{provider:'v8',include:['src/**/*.{ts,tsx}'],reporter:['text','json-summary','lcov'],reportsDirectory:'../docs/evidence/phase-05/frontend-coverage'}}})
