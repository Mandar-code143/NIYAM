import type { DocumentResponse, SectionSummary } from "@/lib/api";

export type LibraryTreeNodeKind = "document" | "part" | "chapter" | "group" | "provision";

export interface LibraryTreeNode {
  id: string;
  kind: LibraryTreeNodeKind;
  label: string;
  subtitle?: string;
  documentId: string;
  provision?: SectionSummary;
  children: LibraryTreeNode[];
}

export interface LibraryProvisionSelection {
  documentId: string;
  sectionId: string;
}

export interface LibraryTreeBuildResult {
  nodes: LibraryTreeNode[];
  provisionCount: number;
  cyclicCount: number;
  orphanParentCount: number;
}

export interface DocumentOption {
  document: DocumentResponse;
}
