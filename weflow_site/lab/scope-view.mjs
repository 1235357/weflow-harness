import { evaluateScopeRecall } from "./engines/scope-engine.mjs";

const policy = {
  "org:spartina": { enterprise_access: true },
  "project:open-showcase": { enterprise_access: true },
  "group:private-isolated": { enterprise_access: false, isolated: true },
};

export const ALL_CHATS = Object.keys(policy).join(", ");
export const PRIVATE_CHAT = "group:private-isolated";

// Short fictional messages illustrate the three records. Visibility comes
// from the same policy and fixture IDs as the detailed view.
const examples = {
  doc_org_arch: ["Team", "The service checks access before it searches."],
  doc_proj_showcase: ["Project", "The release guide is ready."],
  doc_priv_household: ["Private", "Pick up groceries at six."],
};

export function readNotes(documents, caller, requested = ALL_CHATS) {
  const groups = requested.split(",").map((s) => s.trim()).filter(Boolean);
  // Keep the query empty. A keyword would also filter by topic and hide
  // the very difference between callers that this example illustrates.
  const result = evaluateScopeRecall(documents, groups, caller, "", policy);
  const visible = new Set(result.items.map((item) => item.id));
  const notes = documents.map(({ id, title }) => {
    const [source, text] = examples[id] ?? ["Other", title];
    return { source, text: visible.has(id) ? text : null };
  });
  return { ...result, notes };
}
