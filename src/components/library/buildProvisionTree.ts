import type { DocumentResponse, SectionSummary } from "@/lib/api";
import type { LibraryTreeBuildResult, LibraryTreeNode } from "./library-types";

function compareProvisions(a: SectionSummary, b: SectionSummary): number {
  if (a.page_start !== b.page_start) {
    return a.page_start - b.page_start;
  }
  return a.id.localeCompare(b.id, undefined, { numeric: true, sensitivity: "base" });
}

function formatProvisionTitle(section: SectionSummary): string {
  const prefix =
    section.provision_type === "rule"
      ? `Rule ${section.provision_number}`
      : section.provision_type === "schedule"
        ? `Schedule ${section.provision_number}`
        : `Section ${section.provision_number}`;
  return section.heading ? `${prefix} — ${section.heading}` : prefix;
}

function fallbackGroupLabel(section: SectionSummary): string {
  if (section.provision_type === "schedule") {
    return "Schedules";
  }
  if (section.provision_type === "rule") {
    return "Rules";
  }
  return "Other provisions";
}

function hasCycleToRoot(
  startId: string,
  byId: Map<string, SectionSummary>,
): { cyclic: boolean; missingParent: boolean } {
  const seen = new Set<string>([startId]);
  let curr = byId.get(startId);
  while (curr && curr.parent_section_id) {
    const parentId = curr.parent_section_id;
    if (seen.has(parentId)) {
      return { cyclic: true, missingParent: false };
    }
    const parent = byId.get(parentId);
    if (!parent) {
      return { cyclic: false, missingParent: true };
    }
    seen.add(parentId);
    curr = parent;
  }
  return { cyclic: false, missingParent: false };
}

/**
 * Build a deterministic, cycle-safe statutory tree from stored DB sections.
 * Every input section appears exactly once; missing hierarchy falls back honestly
 * to document-type groups (`Rules`, `Schedules`, or `Other provisions`).
 */
export function buildProvisionTree(
  document: DocumentResponse,
  sections: SectionSummary[],
): LibraryTreeBuildResult {
  const sorted = [...sections].sort(compareProvisions);
  const byId = new Map<string, SectionSummary>(sorted.map((s) => [s.id, s]));

  const childrenByParent = new Map<string, SectionSummary[]>();
  const topLevel: SectionSummary[] = [];
  let cyclicCount = 0;
  let orphanParentCount = 0;

  for (const sec of sorted) {
    const parentId = sec.parent_section_id;
    if (!parentId) {
      topLevel.push(sec);
      continue;
    }
    const { cyclic, missingParent } = hasCycleToRoot(sec.id, byId);
    if (cyclic) {
      cyclicCount += 1;
      topLevel.push(sec);
      continue;
    }
    if (missingParent) {
      orphanParentCount += 1;
      topLevel.push(sec);
      continue;
    }
    const bucket = childrenByParent.get(parentId) ?? [];
    bucket.push(sec);
    childrenByParent.set(parentId, bucket);
  }

  const emitted = new Set<string>();

  const buildProvisionNode = (sec: SectionSummary): LibraryTreeNode => {
    emitted.add(sec.id);
    const directChildren = (childrenByParent.get(sec.id) ?? []).filter(
      (child) => !emitted.has(child.id),
    );
    return {
      id: sec.id,
      kind: "provision",
      label: formatProvisionTitle(sec),
      subtitle:
        sec.page_start === sec.page_end
          ? `p. ${sec.page_start}`
          : `pp. ${sec.page_start}–${sec.page_end}`,
      documentId: document.id,
      provision: sec,
      children: directChildren.map(buildProvisionNode),
    };
  };

  // Group top-level provisions by part_name -> chapter_name (preserving document encounter order).
  const rootGroups = new Map<string, LibraryTreeNode>();
  const chapterGroupsByKey = new Map<string, LibraryTreeNode>();
  const orderedRootNodes: LibraryTreeNode[] = [];

  for (const sec of topLevel) {
    if (emitted.has(sec.id)) {
      continue;
    }
    const provisionNode = buildProvisionNode(sec);
    const partLabel = sec.part_name?.trim() || null;
    const chapterLabel = sec.chapter_name?.trim() || null;

    if (partLabel) {
      let partNode = rootGroups.get(`part:${partLabel}`);
      if (!partNode) {
        partNode = {
          id: `${document.id}::part::${partLabel}`,
          kind: "part",
          label: partLabel,
          documentId: document.id,
          children: [],
        };
        rootGroups.set(`part:${partLabel}`, partNode);
        orderedRootNodes.push(partNode);
      }

      if (chapterLabel) {
        const chapKey = `${partLabel}::${chapterLabel}`;
        let chapNode = chapterGroupsByKey.get(chapKey);
        if (!chapNode) {
          chapNode = {
            id: `${document.id}::chapter::${chapKey}`,
            kind: "chapter",
            label: chapterLabel,
            documentId: document.id,
            children: [],
          };
          chapterGroupsByKey.set(chapKey, chapNode);
          partNode.children.push(chapNode);
        }
        chapNode.children.push(provisionNode);
      } else {
        partNode.children.push(provisionNode);
      }
      continue;
    }

    if (chapterLabel) {
      let chapNode = rootGroups.get(`chapter:${chapterLabel}`);
      if (!chapNode) {
        chapNode = {
          id: `${document.id}::chapter::${chapterLabel}`,
          kind: "chapter",
          label: chapterLabel,
          documentId: document.id,
          children: [],
        };
        rootGroups.set(`chapter:${chapterLabel}`, chapNode);
        orderedRootNodes.push(chapNode);
      }
      chapNode.children.push(provisionNode);
      continue;
    }

    const fallback = fallbackGroupLabel(sec);
    let groupNode = rootGroups.get(`group:${fallback}`);
    if (!groupNode) {
      groupNode = {
        id: `${document.id}::group::${fallback}`,
        kind: "group",
        label: fallback,
        documentId: document.id,
        children: [],
      };
      rootGroups.set(`group:${fallback}`, groupNode);
      orderedRootNodes.push(groupNode);
    }
    groupNode.children.push(provisionNode);
  }

  return {
    nodes: orderedRootNodes,
    provisionCount: emitted.size,
    cyclicCount,
    orphanParentCount,
  };
}
