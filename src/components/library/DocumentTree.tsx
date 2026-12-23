import { useMemo, useRef, type KeyboardEvent } from "react";

import type { LibraryTreeNode } from "./library-types";
import { TreeNode } from "./TreeNode";

interface DocumentTreeProps {
  documentTitle: string;
  nodes: LibraryTreeNode[];
  expandedIds: Set<string>;
  selectedSectionId: string | null;
  onToggleNode: (nodeId: string) => void;
  onExpandAll: (nodeIds: string[]) => void;
  onCollapseAll: () => void;
  onSelectProvision: (sectionId: string) => void;
}

function collectGroupIds(nodes: LibraryTreeNode[]): string[] {
  const ids: string[] = [];
  for (const node of nodes) {
    if (node.children.length > 0) {
      ids.push(node.id);
      ids.push(...collectGroupIds(node.children));
    }
  }
  return ids;
}

export function DocumentTree({
  documentTitle,
  nodes,
  expandedIds,
  selectedSectionId,
  onToggleNode,
  onExpandAll,
  onCollapseAll,
  onSelectProvision,
}: DocumentTreeProps) {
  const treeRef = useRef<HTMLDivElement>(null);
  const allGroupIds = useMemo(() => collectGroupIds(nodes), [nodes]);

  const handleTreeKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") {
      return;
    }
    const items = Array.from(
      treeRef.current?.querySelectorAll<HTMLElement>('[role="treeitem"]') ?? [],
    );
    if (items.length === 0) return;
    const currentIdx = items.indexOf(document.activeElement as HTMLElement);
    if (currentIdx < 0) return;
    event.preventDefault();
    const nextIdx =
      event.key === "ArrowDown"
        ? Math.min(items.length - 1, currentIdx + 1)
        : Math.max(0, currentIdx - 1);
    items[nextIdx]?.focus();
  };

  const renderBranch = (branch: LibraryTreeNode[], level: number) =>
    branch.map((node) => {
      const isExpanded = expandedIds.has(node.id);
      const isSelected = node.kind === "provision" && node.provision?.id === selectedSectionId;
      return (
        <div key={node.id} role="group">
          <TreeNode
            node={node}
            level={level}
            isExpanded={isExpanded}
            isSelected={isSelected}
            onToggle={onToggleNode}
            onSelectProvision={onSelectProvision}
          />
          {node.children.length > 0 && isExpanded && (
            <div className="mt-0.5 space-y-0.5">{renderBranch(node.children, level + 1)}</div>
          )}
        </div>
      );
    });

  return (
    <div>
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="font-mono text-[10px] tracking-[0.14em] text-muted-foreground uppercase">
          Provision Hierarchy
        </span>
        {allGroupIds.length > 0 && (
          <div className="flex items-center gap-2 font-mono text-[11px]">
            <button
              type="button"
              onClick={() => onExpandAll(allGroupIds)}
              className="text-primary hover:underline"
            >
              Expand all
            </button>
            <span className="text-border-strong">·</span>
            <button
              type="button"
              onClick={onCollapseAll}
              className="text-muted-foreground hover:text-foreground hover:underline"
            >
              Collapse all
            </button>
          </div>
        )}
      </div>

      {nodes.length === 0 ? (
        <div className="rounded-sm border border-border bg-background p-6 text-center text-xs text-muted-foreground">
          No provisions have been parsed for {documentTitle} yet.
        </div>
      ) : (
        <div
          ref={treeRef}
          role="tree"
          aria-label={`${documentTitle} provision tree`}
          onKeyDown={handleTreeKeyDown}
          className="max-h-[560px] space-y-1 overflow-y-auto rounded-sm border border-border bg-background p-2"
        >
          {renderBranch(nodes, 1)}
        </div>
      )}
    </div>
  );
}
