/** Operation definitions are independent of OpenCode's plugin entrypoint. */
type Schema = Record<string, any>
class Field {
  value: Schema
  required = true
  constructor(value: Schema) { this.value = value }
  describe(description: string) { this.value.description = description; return this }
  optional() { this.required = false; return this }
  array() { return new Field({ type: "array", items: this.value }) }
}
export type OperationContext = {
  worktree: string
  sessionID: string
  agent: string
  abort: AbortSignal
  metadata: (value: any) => void
  assertPermission: (action: string, resources: string[]) => Promise<void>
}
export function tool(definition: {
  description: string
  args: Record<string, Field>
  execute: (args: any, context: OperationContext) => Promise<any>
}) {
  return {
    ...definition,
    input: {
      type: "object",
      properties: Object.fromEntries(Object.entries(definition.args).map(([k, v]) => [k, v.value])),
      required: Object.entries(definition.args).filter(([, v]) => v.required).map(([k]) => k),
      additionalProperties: false,
    },
  }
}
tool.schema = {
  string: () => new Field({ type: "string" }),
  number: () => new Field({ type: "number" }),
  boolean: () => new Field({ type: "boolean" }),
  array: (field: Field) => field.array(),
}
