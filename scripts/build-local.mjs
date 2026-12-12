import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
const root = fileURLToPath(new URL("../apps/web/", import.meta.url));
const next = fileURLToPath(new URL("../apps/web/node_modules/next/dist/bin/next", import.meta.url));
const result = spawnSync(process.execPath, [next, "build"], {
  cwd: root, env: { ...process.env, MYTOOLS_STATIC_EXPORT: "1" }, stdio: "inherit", windowsHide: true,
});
if (result.error) console.error(result.error.message);
process.exit(result.status ?? 1);
