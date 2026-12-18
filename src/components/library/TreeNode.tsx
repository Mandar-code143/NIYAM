import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  FileText,
  Folder,
  FolderOpen,
} from "lucide-react";

import { cn } from "@/lib/utils";
import type { LibraryTreeNode } from "./library-types";

interface TreeNodeProps {
  node: LibraryTreeNode;
  level: number;
  isExpanded: boolean;
  isSelected: boolean;
  onToggle: (nodeId: string) => void;
  onSelectProvision: (sectionId: string) => void;
}

export function TreeNode({
  node,
  level,
  isExpanded,
  isSelected,
  onToggle,
  onSelectProvision,
}: TreeNodeProps) {
  const isGroup = node.kind !== "provision";
  const hasChildren = node.children.length > 0;
  const parseWarning =
    node.provision && node.provision.parse_status !== "parsed" ? node.provision.parse_status : null;

  const handleClick = () => {
    if (node.kind === "provision" && node.provision) {
      onSelectProvision(node.provision.id);
    } else if (hasChildren) {
      onToggle(node.id);
    }
  };

  return (
    <div
      role="treeitem"
      aria-level={level}
      aria-expanded={hasChildren ? isExpanded : undefined}
      aria-selected={node.kind === "provision" ? isSelected : undefined}
      data-tree-node-id={node.id}
      tabIndex={0}
      onClick={handleClick}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          handleClick();
        } else if (event.key === "ArrowRight" && hasChildren && !isExpanded) {
          event.preventDefault();
          onToggle(node.id);
        } else if (event.key === "ArrowLeft" && hasChildren && isExpanded) {
          event.preventDefault();
          onToggle(node.id);
        }
      }}
      style={{ paddingLeft: `${Math.max(8, (level - 1) * 14 + 8)}px` }}
      className={cn(
        "group flex cursor-pointer items-start gap-2 rounded-sm px-2 py-1.5 text-left text-xs transition-colors focus:ring-1 focus:ring-primary focus:outline-none",
        isSelected
          ? "bg-accent text-foreground ring-1 ring-primary/40"
          : isGroup
            ? "font-medium text-foreground hover:bg-muted/70"
            : "text-foreground/90 hover:bg-accent/50",
      )}
    >
      {hasChildren ? (
        <button
          type="button"
          tabIndex={-1}
          onClick={(e) => {
            e.stopPropagation();
            onToggle(node.id);
          }}
          aria-label={isExpanded ? `Collapse ${node.label}` : `Expand ${node.label}`}
          className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-sm text-muted-foreground hover:bg-muted hover:text-foreground"
        >
          {isExpanded ? (
            <ChevronDown className="h-3.5 w-3.5" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5" />
          )}
        </button>
      ) : (
        <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center text-muted-foreground/70">
          {isGroup ? (
            <Folder className="h-3.5 w-3.5" />
          ) : (
            <FileText className="h-3 w-3 text-primary/80" />
          )}
        </span>
      )}

      {isGroup && hasChildren && (
        <span className="mt-0.5 shrink-0 text-primary/80">
          {isExpanded ? <FolderOpen className="h-3.5 w-3.5" /> : <Folder className="h-3.5 w-3.5" />}
        </span>
      )}

      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className={cn("truncate", isGroup ? "font-mono text-[11px] tracking-wide" : "")}>
            {node.label}
          </span>
          <div className="flex shrink-0 items-center gap-1.5">
            {parseWarning && (
              <span
                title={`Parser status: ${parseWarning}`}
                className="inline-flex items-center gap-0.5 rounded-sm bg-gold-soft px-1 py-0.5 font-mono text-[10px] text-warning"
              >
                <AlertTriangle className="h-2.5 w-2.5" />
                {parseWarning}
              </span>
            )}
            {node.subtitle && (
              <span className="font-mono text-[10px] text-muted-foreground">{node.subtitle}</span>
            )}
            {isGroup && (
              <span className="rounded-sm bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                {node.children.length}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
