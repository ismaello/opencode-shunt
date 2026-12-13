import { exact } from "./lib/exact.ts"
try {
  const [root, json] = process.argv.slice(2)
  console.log(await exact(root, JSON.parse(json), AbortSignal.timeout(15_000)))
} catch (error: any) { console.error(error.message); process.exitCode = 1 }
