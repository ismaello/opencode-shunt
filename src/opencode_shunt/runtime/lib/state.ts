import os from "node:os"
import path from "node:path"
export const DATA_DIR = process.env.SHUNT_DATA_DIR || path.join(os.homedir(), ".local", "share", "opencode-shunt")
