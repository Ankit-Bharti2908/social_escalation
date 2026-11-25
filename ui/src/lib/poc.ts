// Business-unit point-of-contact directory + routing (UI-only mock).
// The "Route to BU POC" action on a case resolves the owning BU (from the mention text + the
// extracted product) and previews a handoff email to that BU's POC. It is front-end only for now —
// it shows the sample POC address and toasts success; no email actually leaves the system. Wire
// this to a real directory / notification service later (the shape is intentionally simple).
import { buFromProduct, resolveBU } from "./bu";

export interface BuPoc {
  bu: string;
  poc_name: string;
  poc_email: string;
}

// Sample directory — one POC per inferred BU (the BU set lives in lib/bu.ts). Replace with a real lookup.
export const BU_POC_DIRECTORY: Record<string, BuPoc> = {
  Health: { bu: "Health", poc_name: "Anjali Mehta", poc_email: "health-orm@example.com" },
  Motor: { bu: "Motor", poc_name: "Rohan Verma", poc_email: "motor-orm@example.com" },
  "Two Wheeler": { bu: "Two Wheeler", poc_name: "Karan Mehta", poc_email: "twowheeler-orm@example.com" },
  "Term Life": { bu: "Term Life", poc_name: "Priya Singh", poc_email: "termlife-orm@example.com" },
  Investments: { bu: "Investments", poc_name: "Nikhil Rao", poc_email: "investments-orm@example.com" },
  Travel: { bu: "Travel", poc_name: "Sara Iyer", poc_email: "travel-orm@example.com" },
  Unclassified: { bu: "Other / General", poc_name: "ORM Desk", poc_email: "orm-desk@example.com" },
};

/** Every BU POC — for showing the sample routing directory in the UI. */
export const BU_POCS: BuPoc[] = Object.values(BU_POC_DIRECTORY);

/** Look up the POC for an (already-resolved) BU label; falls back to the general ORM desk. */
export function pocForBU(bu?: string | null): BuPoc {
  return (bu && BU_POC_DIRECTORY[bu]) || BU_POC_DIRECTORY.Unclassified;
}

/** Routing agent: resolve a case's owning BU from its text + product, then its POC. */
export function routePoc(content: string | null | undefined, product?: string | null): { bu: string; poc: BuPoc } {
  const bu = resolveBU(content, product);
  return { bu, poc: pocForBU(bu) };
}

/** Map a product (Health / Motor / TwoWheeler / Other) directly to its BU POC. */
export function buForProduct(product?: string | null): BuPoc {
  return pocForBU(buFromProduct(product) ?? "Unclassified");
}
