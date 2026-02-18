/// <reference types="vite/client" />

// vis-network ships a standalone bundle without a typed subpath export;
// declare it here so TypeScript can resolve the import.
declare module "vis-network/standalone" {
  export { Network } from "vis-network";
  export type { Data, Options, Node, Edge } from "vis-network";
}
