import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { FileUp, Globe, Loader2, RotateCcw } from "lucide-react";
import { useState, type FormEvent } from "react";

import {
  getDocuments,
  importDocumentFromUrl,
  retryCustomDocumentIngestion,
  uploadDocumentFile,
  type DocumentResponse,
} from "@/lib/api";

export function CustomDocumentImportPanel({ isOffline }: { isOffline: boolean }) {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"file" | "url">("file");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [documentType, setDocumentType] = useState("act");
  const [year, setYear] = useState(2025);
  const [jurisdiction, setJurisdiction] = useState("India");
  const [issuingAuthority, setIssuingAuthority] = useState("Ministry of Electronics & IT");
  const [officialUrl, setOfficialUrl] = useState("");
  const [lastImported, setLastImported] = useState<DocumentResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const docsQuery = useQuery({
    queryKey: ["documents"],
    queryFn: ({ signal }) => getDocuments(signal),
    enabled: !isOffline,
    retry: false,
  });

  const customDocs = (docsQuery.data ?? []).filter((d) => d.is_custom_upload);

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["documents"] }),
      queryClient.invalidateQueries({ queryKey: ["backend-health"] }),
      queryClient.invalidateQueries({ queryKey: ["retrieval-status"] }),
    ]);
  };

  const fileMutation = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Select a .pdf or .html file to upload.");
      const form = new FormData();
      form.append("file", file);
      form.append("title", title);
      form.append("document_type", documentType);
      form.append("year", String(year));
      form.append("jurisdiction", jurisdiction);
      form.append("issuing_authority", issuingAuthority);
      form.append("official_url", officialUrl);
      form.append("visibility", "private");
      return uploadDocumentFile(form);
    },
    onSuccess: async (doc) => {
      setLastImported(doc);
      setErrorMsg(null);
      setFile(null);
      setTitle("");
      await invalidateAll();
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "File upload failed.");
    },
  });

  const urlMutation = useMutation({
    mutationFn: () =>
      importDocumentFromUrl({
        url,
        title,
        document_type: documentType,
        year,
        jurisdiction,
        issuing_authority: issuingAuthority,
        visibility: "private",
      }),
    onSuccess: async (doc) => {
      setLastImported(doc);
      setErrorMsg(null);
      setUrl("");
      setTitle("");
      await invalidateAll();
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "Official URL import failed.");
    },
  });

  const retryMutation = useMutation({
    mutationFn: (docId: string) => retryCustomDocumentIngestion(docId),
    onSuccess: async (doc) => {
      setLastImported(doc);
      await invalidateAll();
    },
  });

  const busy = fileMutation.isPending || urlMutation.isPending;

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    if (tab === "file") {
      fileMutation.mutate();
    } else {
      urlMutation.mutate();
    }
  }

  return (
    <section className="space-y-4 rounded-sm border border-border bg-card p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div>
          <div className="font-mono text-[10px] tracking-[0.14em] text-primary uppercase">
            Custom Legal Document Ingestion
          </div>
          <h2 className="mt-0.5 font-serif text-lg font-semibold text-foreground">
            Upload PDF / HTML or Import Official Government URL
          </h2>
        </div>

        <div className="flex gap-1.5">
          <button
            type="button"
            onClick={() => setTab("file")}
            className={`inline-flex items-center gap-1.5 rounded-sm border px-3 py-1.5 font-mono text-xs ${
              tab === "file"
                ? "border-primary bg-accent text-accent-foreground"
                : "border-border bg-background text-muted-foreground"
            }`}
          >
            <FileUp className="h-3.5 w-3.5" />
            Upload PDF / HTML
          </button>
          <button
            type="button"
            onClick={() => setTab("url")}
            className={`inline-flex items-center gap-1.5 rounded-sm border px-3 py-1.5 font-mono text-xs ${
              tab === "url"
                ? "border-primary bg-accent text-accent-foreground"
                : "border-border bg-background text-muted-foreground"
            }`}
          >
            <Globe className="h-3.5 w-3.5" />
            Official HTTPS URL
          </button>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {tab === "file" ? (
            <div className="sm:col-span-2 lg:col-span-3">
              <label className="block font-mono text-[10px] text-muted-foreground uppercase">
                Document File (.pdf, .html, .htm — max 25 MB)
              </label>
              <input
                type="file"
                accept=".pdf,.html,.htm,application/pdf,text/html"
                disabled={busy || isOffline}
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="mt-1 block w-full rounded-sm border border-border-strong bg-background px-3 py-2 text-xs"
              />
            </div>
          ) : (
            <div className="sm:col-span-2 lg:col-span-3">
              <label className="block font-mono text-[10px] text-muted-foreground uppercase">
                Official Government HTTPS URL (.gov.in / .nic.in)
              </label>
              <input
                type="url"
                required
                placeholder="https://www.meity.gov.in/..."
                disabled={busy || isOffline}
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
              />
            </div>
          )}

          <div>
            <label className="block font-mono text-[10px] text-muted-foreground uppercase">
              Document Title
            </label>
            <input
              type="text"
              required
              placeholder="e.g. CERT-In Cyber Security Directions 2022"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
            />
          </div>

          <div>
            <label className="block font-mono text-[10px] text-muted-foreground uppercase">
              Document Type
            </label>
            <select
              value={documentType}
              onChange={(e) => setDocumentType(e.target.value)}
              className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-2.5 text-xs"
            >
              <option value="act">Act</option>
              <option value="rules">Rules</option>
              <option value="regulation">Regulation</option>
              <option value="notification">Notification</option>
              <option value="circular">Circular</option>
              <option value="guideline">Guideline</option>
              <option value="order">Order</option>
            </select>
          </div>

          <div>
            <label className="block font-mono text-[10px] text-muted-foreground uppercase">
              Year
            </label>
            <input
              type="number"
              min={1850}
              max={2100}
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
            />
          </div>

          <div>
            <label className="block font-mono text-[10px] text-muted-foreground uppercase">
              Jurisdiction
            </label>
            <input
              type="text"
              value={jurisdiction}
              onChange={(e) => setJurisdiction(e.target.value)}
              className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
            />
          </div>

          <div>
            <label className="block font-mono text-[10px] text-muted-foreground uppercase">
              Issuing Authority
            </label>
            <input
              type="text"
              value={issuingAuthority}
              onChange={(e) => setIssuingAuthority(e.target.value)}
              className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
            />
          </div>

          {tab === "file" && (
            <div>
              <label className="block font-mono text-[10px] text-muted-foreground uppercase">
                Source URL (optional)
              </label>
              <input
                type="url"
                placeholder="https://..."
                value={officialUrl}
                onChange={(e) => setOfficialUrl(e.target.value)}
                className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
              />
            </div>
          )}
        </div>

        {errorMsg && (
          <div className="rounded-sm border border-destructive/35 bg-destructive/10 px-3 py-2 text-xs text-destructive">
            {errorMsg}
          </div>
        )}

        <button
          type="submit"
          disabled={busy || isOffline}
          className="inline-flex h-9 items-center gap-2 rounded-sm bg-primary px-4 font-mono text-xs font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
        >
          {busy ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <FileUp className="h-3.5 w-3.5" />
          )}
          <span>{busy ? "Extracting, parsing & indexing…" : "Import & Ingest Document"}</span>
        </button>
      </form>

      {lastImported && (
        <div className="rounded-sm border border-primary/30 bg-accent/50 p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="font-semibold text-foreground">{lastImported.title}</span>{" "}
              <span className="font-mono text-[11px] text-primary">
                ({lastImported.id} · {lastImported.ingestion_status} ·{" "}
                {lastImported.provision_count} provisions)
              </span>
            </div>
            <Link
              to="/sources"
              search={{ documentId: lastImported.id, sectionId: undefined }}
              className="font-mono text-xs text-primary underline"
            >
              Open in Statutory Library →
            </Link>
          </div>
          {lastImported.warnings.length > 0 && (
            <ul className="mt-2 list-disc pl-4 text-[11px] text-warning">
              {lastImported.warnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {customDocs.length > 0 && (
        <div className="border-t border-border pt-3">
          <div className="font-mono text-[10px] text-muted-foreground uppercase">
            Your Uploaded Documents ({customDocs.length})
          </div>
          <div className="mt-2 space-y-2">
            {customDocs.map((d) => (
              <div
                key={d.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-border bg-background px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-medium text-foreground">{d.title}</span>{" "}
                  <span className="font-mono text-[10px] text-muted-foreground">
                    ({d.source_format?.toUpperCase()} · {d.provision_count} provisions ·{" "}
                    {d.ingestion_status})
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={retryMutation.isPending}
                    onClick={() => retryMutation.mutate(d.id)}
                    className="inline-flex items-center gap-1 rounded-sm border border-border px-2 py-1 font-mono text-[10px] hover:bg-muted"
                  >
                    <RotateCcw className="h-3 w-3" /> Retry
                  </button>
                  <Link
                    to="/sources"
                    search={{ documentId: d.id, sectionId: undefined }}
                    className="font-mono text-[11px] text-primary hover:underline"
                  >
                    Library →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
