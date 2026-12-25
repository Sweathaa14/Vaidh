
"use client";

import Brand from "../components/components/shared/Brand";
import SectionLabel from "../components/components/shared/SectionLabel";
import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  Activity, ArrowRight, Bell, BookOpen, Check, CheckCircle2,
  ChevronRight, FileText, FolderOpen, History, LayoutDashboard,
  LogOut, MessageSquare, PanelLeftClose, PanelLeftOpen, Plus,
  Search, ShieldCheck, Sparkles, X, XCircle,
} from "lucide-react";

const API = "http://localhost:8000";
const MATTER_ID = "A-ACQ-001";

type User = {
  id: string;
  name: string;
  email: string;
  role: string;
};

type DocumentItem = {
  id: string;
  title: string;
  uploaded_at?: string;
};

type Revision = {
  id: string;
  version_number: number | string;
  content: string;
  change_note?: string;
  created_at?: string;
  author?: string;
};

type Branch = {
  id: string;
  name: string;
  base_revision_id: string;
  created_by?: string;
  created_at?: string;
  author?: string;
  total_revisions: number;
};

type Proposal = {
  proposal_id: string;
  original_text: string;
  proposed_text: string;
  status: string;
};

type MergeConflict = {
  conflict_id: string;
  base_text: string;
  target_text: string;
  source_text: string;
  start_line: number;
  end_line: number;
};

type ActivityItem = {
  id: string;
  matter_id: string;
  user_name: string;
  action: string;
  entity_type: string | null;
  entity_id: string | null;
  description: string;
  created_at: string;
};

type MergePreview = {
  merge_id: string;
  source_branch_id: string;
  target_branch_id: string;
  source_revision_id: string;
  target_revision_id: string;
  base_revision_id: string;
  status: "ready" | "conflicts_found";
  preview_content: string | null;
  conflicts: MergeConflict[];
  conflict_count: number;
};

type ApiError = {
  detail?: string;
  message?: string;
};

type ApiOptions = RequestInit & {
  headers?: HeadersInit;
};

async function api<T = Record<string, unknown>>(
  path: string,
  options: ApiOptions = {}
): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    ...options,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
  });

  const data: unknown = await response.json().catch(() => ({}));

  if (!response.ok) {
    const err = data as ApiError;
    throw new Error(
      err.detail || err.message || `Request failed (${response.status})`
    );
  }

  return data as T;
}

const transition = {
  duration: 0.22,
  ease: "easeOut" as const,
};

function initials(name: string) {
  return name
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

function formatDate(date?: string) {
  if (!date) return "Recent";

  const parsed = new Date(date);

  if (Number.isNaN(parsed.getTime())) return "Recent";

  return parsed.toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export default function Home() {
  const reduceMotion = useReducedMotion();

  const [user, setUser] = useState<User | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [documentId, setDocumentId] = useState("");
  const [documentTitle, setDocumentTitle] = useState("");
  const [revision, setRevision] = useState<Revision | null>(null);
  const [content, setContent] = useState("");

  const [instruction, setInstruction] = useState(
    "Make this clause clearer and more precise while preserving its legal meaning."
  );

  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [history, setHistory] = useState<Revision[]>([]);

  // Branch management
  const [branches, setBranches] = useState<Branch[]>([]);
  const [activeBranch, setActiveBranch] = useState<Branch | null>(null);
  const [baseRevisionId, setBaseRevisionId] = useState("");
  const [branchName, setBranchName] = useState("");
  const [showBranchCreator, setShowBranchCreator] = useState(false);
  const [branchLoading, setBranchLoading] = useState(false);

  // Merge management
  const [sourceBranchId, setSourceBranchId] = useState("");
  const [targetBranchId, setTargetBranchId] = useState("");
  const [mergePreview, setMergePreview] = useState<MergePreview | null>(null);
  const [mergeContent, setMergeContent] = useState("");
  const [mergeLoading, setMergeLoading] = useState(false);
  const [mergeApproved, setMergeApproved] = useState(false);
  const [resolutionNote, setResolutionNote] = useState(
    "Approved branch merge"
  );

  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [assistantOpen, setAssistantOpen] = useState(true);
  const [search, setSearch] = useState("");
  const [activeTab, setActiveTab] = useState("editor");
  const [activity, setActivity] = useState<ActivityItem[]>([]);
  const [activityLoading, setActivityLoading] = useState(false);

  const editorRef = useRef<HTMLTextAreaElement>(null);

  const loadDocuments = useCallback(async () => {
    const result = await api<{ documents: DocumentItem[] }>(
      `/matters/${MATTER_ID}/documents`
    );

    setDocuments(result.documents || []);
  }, []);

  const loadHistory = useCallback(async (id: string) => {
    const result = await api<{ revisions: Revision[] }>(
      `/documents/${id}/revisions`
    );

    setHistory(result.revisions || []);
  }, []);

  const loadBranches = useCallback(async (id: string) => {
    const result = await api<{ branches: Branch[] }>(
      `/documents/${id}/branches`
    );

    setBranches(result.branches || []);
  }, []);

  const loadDocument = useCallback(
    async (id: string) => {
      setLoading(true);
      setError("");
      setNotice("");
      setProposal(null);

      setMergePreview(null);
      setMergeContent("");
      setMergeApproved(false);
      setActiveTab("editor");

      try {
        const result = await api<{
          document: { title: string };
          latest_revision: Revision | null;
        }>(`/documents/${id}`);

        setDocumentId(id);
        setDocumentTitle(result.document.title);
        setRevision(result.latest_revision);
        setContent(result.latest_revision?.content || "");

        setActiveBranch(null);
        setBaseRevisionId(result.latest_revision?.id || "");
        setShowBranchCreator(false);

        await Promise.all([
          loadHistory(id),
          loadBranches(id),
        ]);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Unable to load document"
        );
      } finally {
        setLoading(false);
      }
    },
    [loadHistory, loadBranches]
  );

  const checkSession = useCallback(async () => {
    try {
      const result = await api<{ user: User }>("/auth/me");

      setUser(result.user);
      await loadDocuments();
    } catch {
      setUser(null);
    }
  }, [loadDocuments]);

  useEffect(() => {
    void checkSession();
  }, [checkSession]);

  // Switch to a branch and load its revision history.
  async function switchBranch(branchId: string) {
    setBranchLoading(true);
    setError("");
    setNotice("");
    setProposal(null);

    try {
      const result = await api<{
        branch_id: string;
        branch_name: string;
        total_revisions: number;
        revisions: Revision[];
      }>(`/branches/${branchId}/revisions`);

      const selectedBranch = branches.find(
        (branch) => branch.id === branchId
      );

      const branch: Branch = selectedBranch || {
        id: result.branch_id,
        name: result.branch_name,
        base_revision_id: baseRevisionId,
        total_revisions: result.total_revisions || result.revisions.length,
      };

      setActiveBranch(branch);
      setHistory(result.revisions || []);

      const latest = result.revisions?.[0] || null;

      setRevision(latest);
      setContent(latest?.content || "");
      setActiveTab("editor");

      setNotice(`Switched to branch "${result.branch_name}".`);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to switch branch"
      );
    } finally {
      setBranchLoading(false);
    }
  }

  // Return from a branch to the main document.
  async function switchToMainDocument() {
    if (!documentId) return;
    await loadDocument(documentId);
  }

  // Create a branch from a selected main-document revision.
  async function createBranch() {
    if (!documentId || !baseRevisionId || branchName.trim().length < 2) {
      setError("Enter a branch name with at least 2 characters.");
      return;
    }

    setBranchLoading(true);
    setError("");
    setNotice("");

    try {
      const result = await api<{
        branch_id: string;
        name: string;
      }>(`/documents/${documentId}/branches`, {
        method: "POST",
        body: JSON.stringify({
          name: branchName.trim(),
          base_revision_id: baseRevisionId,
        }),
      });

      setBranchName("");
      setShowBranchCreator(false);

      await loadBranches(documentId);
      await switchBranch(result.branch_id);

      setNotice(`Branch "${result.name}" created successfully.`);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to create branch"
      );
    } finally {
      setBranchLoading(false);
    }
  }

  // Save changes as a new branch revision.
  async function saveBranchRevision() {
    if (!activeBranch || !documentId) return;

    setBranchLoading(true);
    setError("");
    setNotice("");

    try {
      await api(`/branches/${activeBranch.id}/revisions`, {
        method: "POST",
        body: JSON.stringify({
          content,
          change_note: "Manual branch edit",
        }),
      });

      const result = await api<{
        revisions: Revision[];
      }>(`/branches/${activeBranch.id}/revisions`);

      setHistory(result.revisions || []);
      setRevision(result.revisions?.[0] || null);

      await loadBranches(documentId);

      setNotice("Branch revision saved successfully.");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to save branch revision"
      );
    } finally {
      setBranchLoading(false);
    }
  }

  // Generate a three-way merge preview.
  async function previewMerge() {
    if (!documentId) return;

    if (!sourceBranchId || !targetBranchId) {
      setError("Select both source and target branches.");
      return;
    }

    if (sourceBranchId === targetBranchId) {
      setError("Source and target branches must be different.");
      return;
    }

    setMergeLoading(true);
    setError("");
    setNotice("");
    setMergePreview(null);
    setMergeApproved(false);
    setMergeContent("");

    try {
      const result = await api<MergePreview>(
        `/documents/${documentId}/merges/preview`,
        {
          method: "POST",
          body: JSON.stringify({
            source_branch_id: sourceBranchId,
            target_branch_id: targetBranchId,
          }),
        }
      );

      setMergePreview(result);

      if (result.preview_content !== null) {
        setMergeContent(result.preview_content);
      } else {
        // Conflicts exist: begin with the target branch's latest content.
        const targetResult = await api<{ revisions: Revision[] }>(
          `/branches/${targetBranchId}/revisions`
        );

        setMergeContent(targetResult.revisions?.[0]?.content || "");
      }

      setNotice(
        result.conflict_count > 0
          ? `${result.conflict_count} merge conflict(s) found. Review and resolve them.`
          : "Merge preview generated successfully. Partner approval is required."
      );

      setActiveTab("merge");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to generate merge preview"
      );
    } finally {
      setMergeLoading(false);
    }
  }

  // Request partner approval.
  async function approveMerge() {
    if (!mergePreview) return;

    setMergeLoading(true);
    setError("");
    setNotice("");

    try {
      await api(`/merges/${mergePreview.merge_id}/approval`, {
        method: "POST",
        body: JSON.stringify({
          decision: "approve",
          comment: "Merge reviewed and approved.",
        }),
      });

      setMergeApproved(true);
      setNotice("Merge approved. You can now complete the merge.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to approve merge"
      );
    } finally {
      setMergeLoading(false);
    }
  }

  // Reject a merge.
  async function rejectMerge() {
    if (!mergePreview) return;

    setMergeLoading(true);
    setError("");
    setNotice("");

    try {
      await api(`/merges/${mergePreview.merge_id}/approval`, {
        method: "POST",
        body: JSON.stringify({
          decision: "reject",
          comment: "Merge rejected during review.",
        }),
      });

      setMergePreview(null);
      setMergeContent("");
      setMergeApproved(false);

      setNotice("Merge rejected. No branch revision was created.");
      setActiveTab("editor");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to reject merge"
      );
    } finally {
      setMergeLoading(false);
    }
  }

  // Complete an approved merge.
  async function resolveMerge() {
    if (!mergePreview) return;

    if (mergeContent.trim().length === 0) {
      setError("Merged content cannot be empty.");
      return;
    }

    if (resolutionNote.trim().length < 3) {
      setError("Resolution note must contain at least 3 characters.");
      return;
    }

    setMergeLoading(true);
    setError("");
    setNotice("");

    try {
      await api(`/merges/${mergePreview.merge_id}/resolve`, {
        method: "POST",
        body: JSON.stringify({
          merged_content: mergeContent,
          resolution_note: resolutionNote.trim(),
        }),
      });

      const completedTargetId = mergePreview.target_branch_id;

      setMergePreview(null);
      setMergeContent("");
      setMergeApproved(false);

      await loadBranches(documentId);
      await switchBranch(completedTargetId);

      setNotice(
        "Merge completed. A new revision was created on the target branch."
      );
      setActiveTab("editor");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to complete merge"
      );
    } finally {
      setMergeLoading(false);
    }
  }

  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setError("");
    setNotice("");
    setLoading(true);

    try {
      const result = await api<{ user: User }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });

      setUser(result.user);
      await loadDocuments();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  async function logout() {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Logout failed");
    } finally {
      setUser(null);
      setDocuments([]);
      setDocumentId("");
      setDocumentTitle("");
      setRevision(null);
      setContent("");
      setProposal(null);
      setHistory([]);
      setBranches([]);
      setActiveBranch(null);
      setBaseRevisionId("");
      setBranchName("");
      setShowBranchCreator(false);
      setPassword("");

      setMergePreview(null);
      setMergeContent("");
      setMergeApproved(false);
      setSourceBranchId("");
      setTargetBranchId("");
      setActiveTab("editor");
    }
  }

  async function saveDocument() {
    if (!documentId || !revision) return;

    setLoading(true);
    setError("");
    setNotice("");

    try {
      await api(`/documents/${documentId}/revisions`, {
        method: "POST",
        body: JSON.stringify({
          content,
          change_note: "Manual document edit",
        }),
      });

      setNotice("New revision saved successfully.");
      await loadDocument(documentId);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to save revision"
      );
    } finally {
      setLoading(false);
    }
  }

  async function generateProposal() {
    if (activeBranch) {
      setError("AI rewriting is currently available only on the main document.");
      return;
    }

    if (!documentId || !editorRef.current) {
      setError("Please open a document first.");
      return;
    }

    const start = editorRef.current.selectionStart;
    const end = editorRef.current.selectionEnd;
    const selectedText = content.slice(start, end);

    if (!selectedText.trim()) {
      setError("Select some text in the document before requesting a rewrite.");
      return;
    }

    if (!revision) {
      setError("No current revision is available.");
      return;
    }

    setGenerating(true);
    setError("");
    setNotice("");
    setProposal(null);

    try {
      const result = await api<Proposal>(
        `/documents/${documentId}/ai-proposals`,
        {
          method: "POST",
          body: JSON.stringify({
            revision_id: revision.id,
            selected_text: selectedText,
            instruction,
          }),
        }
      );

      setProposal(result);
      setNotice("AI proposal is ready for your review.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI rewrite failed");
    } finally {
      setGenerating(false);
    }
  }

  async function acceptProposal() {
    if (!proposal || !documentId || activeBranch) return;

    setLoading(true);
    setError("");
    setNotice("");

    try {
      const result = await api<{ version: number | string }>(
        `/ai-proposals/${proposal.proposal_id}/accept`,
        { method: "POST" }
      );

      setProposal(null);
      setNotice(`Accepted. Version ${result.version} has been created.`);

      await loadDocument(documentId);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to accept proposal"
      );
    } finally {
      setLoading(false);
    }
  }

  async function rejectProposal() {
    if (!proposal) return;

    setLoading(true);
    setError("");
    setNotice("");

    try {
      await api(`/ai-proposals/${proposal.proposal_id}/reject`, {
        method: "POST",
      });

      setProposal(null);
      setNotice("Proposal rejected. The document was not changed.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to reject proposal"
      );
    } finally {
      setLoading(false);
    }
  }

  const filteredDocuments = documents.filter((doc) =>
    doc.title.toLowerCase().includes(search.toLowerCase())
  );

  if (!user) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#f2f3ed] p-5">
        <motion.div
          initial={reduceMotion ? false : { opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={transition}
          className="grid w-full max-w-5xl overflow-hidden rounded-[28px] bg-white shadow-2xl md:grid-cols-2"
        >
          <div className="relative hidden min-h-[560px] flex-col justify-between overflow-hidden bg-[#243d30] p-12 text-white md:flex">
            <div className="absolute -right-28 -top-20 h-96 w-96 rounded-full border border-white/10" />
            <div className="absolute -right-12 -top-4 h-64 w-64 rounded-full border border-white/10" />

            <Brand />

            <div className="relative z-10">
              <p className="mb-5 text-xs font-semibold uppercase tracking-[0.2em] text-[#b4c9b8]">
                A better way to work
              </p>

              <h1 className="max-w-sm text-4xl font-semibold leading-[1.15]">
                Clarity in every clause. Confidence in every decision.
              </h1>

              <p className="mt-5 max-w-sm text-sm leading-7 text-[#d0ddd1]">
                A collaborative workspace for legal teams, documents and
                thoughtful review.
              </p>
            </div>

            <p className="text-xs text-[#b4c9b8]">
              VAIDH · LEGAL DOCUMENT WORKSPACE
            </p>
          </div>

          <form
            onSubmit={login}
            className="flex flex-col justify-center p-8 md:p-14"
          >
            <div className="mb-10 md:hidden">
              <Brand />
            </div>

            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#64806b]">
              Welcome back
            </p>

            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#26352b]">
              Sign in to Vaidh
            </h2>

            <p className="mt-3 text-sm leading-6 text-[#858d83]">
              Continue to your matters and legal documents.
            </p>

            <label className="mb-2 mt-9 text-xs font-semibold text-[#48564b]">
              Email address
            </label>

            <input
              type="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="name@example.com"
              className="w-full rounded-xl border border-[#e4e7df] bg-[#fafbf8] px-4 py-3.5 text-sm text-[#26352b] outline-none transition focus:border-[#64806b]"
            />

            <label className="mb-2 mt-5 text-xs font-semibold text-[#48564b]">
              Password
            </label>

            <input
              type="password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Enter your password"
              className="w-full rounded-xl border border-[#e4e7df] bg-[#fafbf8] px-4 py-3.5 text-sm text-[#26352b] outline-none transition focus:border-[#64806b]"
            />

            {error && (
              <p className="mt-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={loading}
              className="mt-7 flex items-center justify-center gap-2 rounded-xl bg-[#315c49] px-5 py-3.5 text-sm font-semibold text-white transition hover:bg-[#264a39] disabled:opacity-50"
            >
              {loading ? "Signing in..." : "Continue to workspace"}
              <ArrowRight size={16} />
            </button>

            <p className="mt-8 text-center text-xs text-[#a0a69d]">
              Secure legal document collaboration
            </p>
          </form>
        </motion.div>
      </main>
    );
  }

  return (
    <main className="flex h-screen min-h-[650px] overflow-hidden bg-[#f5f5f0] text-[#29352c]">
      <AnimatePresence initial={false}>
        {sidebarOpen && (
          <motion.aside
            initial={reduceMotion ? false : { width: 0, opacity: 0 }}
            animate={{ width: 258, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            transition={transition}
            className="relative z-20 flex shrink-0 flex-col overflow-hidden border-r border-[#e8e9e1] bg-[#fbfcf9]"
          >
            <div className="flex h-[76px] shrink-0 items-center border-b border-[#e8e9e1] px-5">
              <Brand />
            </div>

            <div className="workspace-scroll flex-1 overflow-y-auto px-3 py-6">
              <SectionLabel>Workspace</SectionLabel>

              <button className="mb-1 flex w-full items-center gap-3 rounded-xl bg-[#eaf1eb] px-3 py-2.5 text-left text-sm font-semibold text-[#315c49]">
                <LayoutDashboard size={17} />
                Overview
              </button>

              <button className="mb-1 flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm text-[#707a70] transition hover:bg-[#f0f2ec]">
                <Activity size={17} />
                Activity
              </button>

              <div className="mt-8">
                <div className="flex items-center justify-between px-2">
                  <SectionLabel>Current matter</SectionLabel>

                  <span className="mb-3 rounded-md bg-[#edf0e9] px-2 py-1 text-[9px] font-semibold text-[#6f796c]">
                    ACTIVE
                  </span>
                </div>

                <div className="mb-4 rounded-xl border border-[#e8e9e1] bg-white p-3">
                  <div className="flex items-start gap-2.5">
                    <div className="rounded-lg bg-[#eaf1eb] p-2 text-[#315c49]">
                      <FolderOpen size={17} />
                    </div>

                    <div className="min-w-0">
                      <p className="text-xs font-semibold leading-5 text-[#344238]">
                        Sahyadri Acquisition of Kaveri Devices
                      </p>

                      <p className="mt-1 text-[10px] text-[#92998e]">
                        {MATTER_ID}
                      </p>
                    </div>
                  </div>
                </div>

                <div className="mb-3 flex items-center justify-between px-2">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.15em] text-[#9ba196]">
                    Documents
                  </p>

                  <span className="text-[10px] text-[#9ba196]">
                    {documents.length}
                  </span>
                </div>

                <div className="mb-3 flex items-center gap-2 rounded-lg border border-[#e8e9e1] bg-white px-3 py-2">
                  <Search size={14} className="shrink-0 text-[#a0a69d]" />

                  <input
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Find a document..."
                    className="w-full min-w-0 bg-transparent text-xs outline-none placeholder:text-[#a0a69d]"
                  />
                </div>

                <div className="space-y-1">
                  {filteredDocuments.map((doc, index) => (
                    <motion.button
                      key={doc.id}
                      initial={reduceMotion ? false : { opacity: 0, x: -8 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: index * 0.025 }}
                      onClick={() => void loadDocument(doc.id)}
                      disabled={loading || branchLoading}
                      className={`group flex w-full items-center gap-2.5 rounded-lg px-3 py-2.5 text-left text-xs transition ${
                        documentId === doc.id
                          ? "bg-[#eaf1eb] font-semibold text-[#315c49]"
                          : "text-[#69746a] hover:bg-[#f0f2ec]"
                      }`}
                    >
                      <FileText size={15} className="shrink-0" />

                      <span className="min-w-0 flex-1 truncate">
                        {doc.title}
                      </span>

                      {documentId === doc.id && (
                        <span className="h-1.5 w-1.5 rounded-full bg-[#568266]" />
                      )}
                    </motion.button>
                  ))}

                  {filteredDocuments.length === 0 && (
                    <p className="px-3 py-4 text-xs text-[#969d93]">
                      No matching documents.
                    </p>
                  )}
                </div>
              </div>

              {documentId && (
                <div className="mt-8">
                  <SectionLabel>
                    {activeBranch ? "Branch revisions" : "Recent revisions"}
                  </SectionLabel>

                  <div className="space-y-3 px-2">
                    {history.map((item) => (
                      <div key={item.id} className="flex gap-3">
                        <div className="mt-1 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#eaf1eb] text-[#568266]">
                          <History size={12} />
                        </div>

                        <div className="min-w-0">
                          <p className="text-xs font-semibold text-[#465448]">
                            Version {item.version_number}
                          </p>

                          <p className="mt-1 text-[10px] text-[#90988e]">
                            {item.change_note || "Document revision"}
                          </p>

                          <p className="mt-1 text-[10px] text-[#a3a99f]">
                            {item.author || ""}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="shrink-0 border-t border-[#e8e9e1] p-3">
              <div className="flex items-center gap-3 rounded-xl p-2">
                <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#dce8dd] text-xs font-bold text-[#315c49]">
                  {initials(user.name)}
                </div>

                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-semibold">
                    {user.name}
                  </p>

                  <p className="text-[10px] capitalize text-[#92998e]">
                    {user.role}
                  </p>
                </div>

                <button
                  onClick={logout}
                  title="Sign out"
                  className="rounded-lg p-2 text-[#8c958a] transition hover:bg-[#f0f2ec] hover:text-[#315c49]"
                >
                  <LogOut size={15} />
                </button>
              </div>
            </div>
          </motion.aside>
        )}
      </AnimatePresence>

      <section className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-[76px] shrink-0 items-center justify-between border-b border-[#e8e9e1] bg-[#fbfcf9] px-4 sm:px-7">
          <div className="flex min-w-0 items-center gap-3">
            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className="rounded-lg p-2 text-[#788276] transition hover:bg-[#edf0e9]"
              title="Toggle sidebar"
            >
              {sidebarOpen ? (
                <PanelLeftClose size={18} />
              ) : (
                <PanelLeftOpen size={18} />
              )}
            </button>

            <div className="min-w-0">
              <div className="flex items-center gap-2 text-[10px] text-[#9ba196]">
                <span>Matters</span>
                <ChevronRight size={11} />
                <span className="truncate">Sahyadri Acquisition</span>
              </div>

              <p className="mt-1 truncate text-sm font-semibold text-[#354338]">
                {documentTitle || "Matter workspace"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-4">
            <div className="hidden items-center gap-2 rounded-lg border border-[#e8e9e1] bg-white px-3 py-2 text-[10px] text-[#788276] sm:flex">
              <ShieldCheck size={14} className="text-[#64806b]" />
              Private workspace
            </div>

            <button
              title="Notifications"
              className="rounded-lg p-2 text-[#8a9388] transition hover:bg-[#edf0e9]"
            >
              <Bell size={17} />
            </button>

            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#dce8dd] text-[10px] font-bold text-[#315c49]">
              {initials(user.name)}
            </div>
          </div>
        </header>

        <div className="workspace-scroll flex-1 overflow-y-auto">
          <div className="mx-auto max-w-[1600px] p-4 sm:p-7">
            <motion.div
              initial={reduceMotion ? false : { opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={transition}
              className="mb-6"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="mb-2 flex items-center gap-2">
                    <span className="rounded-full bg-[#e5eee6] px-2.5 py-1 text-[9px] font-semibold uppercase tracking-[0.12em] text-[#4d7659]">
                      Active matter
                    </span>

                    <span className="text-[10px] text-[#a0a69d]">
                      {MATTER_ID}
                    </span>
                  </div>

                  <h1 className="text-xl font-semibold tracking-tight text-[#29382e] sm:text-2xl">
                    Sahyadri Acquisition of Kaveri Devices
                  </h1>

                  <p className="mt-1 text-xs text-[#92998e]">
                    Legal matter workspace · Document collaboration
                  </p>
                </div>

                <div className="flex items-center gap-2 rounded-xl border border-[#e8e9e1] bg-white px-3 py-2 text-xs text-[#687568]">
                  <span className="h-2 w-2 rounded-full bg-[#6c9a72]" />
                  Workspace active
                </div>
              </div>
            </motion.div>

            <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
              {[
                {
                  icon: FileText,
                  label: "Matter documents",
                  value: documents.length,
                  sub: "Available in this matter",
                },
                {
                  icon: History,
                  label: activeBranch ? "Branch version" : "Current version",
                  value: revision ? `V${revision.version_number}` : "—",
                  sub: activeBranch ? activeBranch.name : "Selected document",
                },
                {
                  icon: ShieldCheck,
                  label: "Review workflow",
                  value: "Enabled",
                  sub: "AI suggestions require review",
                },
              ].map((item, index) => (
                <motion.div
                  key={item.label}
                  initial={reduceMotion ? false : { opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: index * 0.06 }}
                  className="soft-shadow rounded-2xl border border-[#e9eae3] bg-white p-4"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-[#828b7f]">
                      {item.label}
                    </span>

                    <item.icon size={17} className="text-[#78927b]" />
                  </div>

                  <p className="mt-3 text-xl font-semibold text-[#354338]">
                    {item.value}
                  </p>

                  <p className="mt-1 text-[10px] text-[#a0a69d]">
                    {item.sub}
                  </p>
                </motion.div>
              ))}
            </div>

            {error && (
              <motion.div
                initial={{ opacity: 0, y: -5 }}
                animate={{ opacity: 1, y: 0 }}
                role="alert"
                className="mb-4 flex items-center gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
              >
                <XCircle size={17} />
                <span className="flex-1">{error}</span>
                <button onClick={() => setError("")}>
                  <X size={15} />
                </button>
              </motion.div>
            )}

            {notice && (
              <motion.div
                initial={{ opacity: 0, y: -5 }}
                animate={{ opacity: 1, y: 0 }}
                role="status"
                className="mb-4 flex items-center gap-3 rounded-xl border border-[#d9e8da] bg-[#edf5ed] p-4 text-sm text-[#426c4c]"
              >
                <CheckCircle2 size={17} />
                <span className="flex-1">{notice}</span>
                <button onClick={() => setNotice("")}>
                  <X size={15} />
                </button>
              </motion.div>
            )}

            {!documentId ? (
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                className="soft-shadow flex min-h-[380px] flex-col items-center justify-center rounded-2xl border border-[#e9eae3] bg-white p-8 text-center"
              >
                <div className="mb-5 flex h-16 w-16 items-center justify-center rounded-2xl bg-[#eaf1eb] text-[#52745b]">
                  <FolderOpen size={28} />
                </div>

                <h2 className="text-lg font-semibold text-[#354338]">
                  Your matter workspace
                </h2>

                <p className="mt-2 max-w-sm text-sm leading-6 text-[#92998e]">
                  Select a document from the sidebar to open its latest
                  revision, review its history and use the AI assistant.
                </p>

                <p className="mt-5 text-xs text-[#a3aa9f]">
                  {documents.length} document
                  {documents.length === 1 ? "" : "s"} available
                </p>
              </motion.div>
            ) : (
              <motion.div
                key={documentId}
                initial={reduceMotion ? false : { opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={transition}
                className={`grid items-start gap-5 ${
                  assistantOpen
                    ? "grid-cols-1 xl:grid-cols-[minmax(0,1fr)_350px]"
                    : "grid-cols-1"
                }`}
              >
                <div className="min-w-0">
                  <div className="soft-shadow overflow-hidden rounded-2xl border border-[#e8e9e1] bg-white">
                    {/* Document toolbar */}
                    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#eceee8] px-5 py-4">
                      <div className="flex min-w-0 items-center gap-3">
                        <div className="rounded-xl bg-[#eaf1eb] p-2.5 text-[#52745b]">
                          <FileText size={19} />
                        </div>

                        <div className="min-w-0">
                          <h2 className="truncate text-sm font-semibold text-[#344238]">
                            {documentTitle}
                          </h2>

                          <p className="mt-1 text-[10px] text-[#9ba196]">
                            {activeBranch
                              ? `Branch: ${activeBranch.name}`
                              : "Main document"}
                            {revision
                              ? ` · Version ${revision.version_number}`
                              : ""}
                            {revision?.created_at
                              ? ` · ${formatDate(revision.created_at)}`
                              : ""}
                          </p>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          value={activeBranch?.id || "main"}
                          onChange={(event) => {
                            const selected = event.target.value;

                            if (selected === "main") {
                              void switchToMainDocument();
                            } else {
                              void switchBranch(selected);
                            }
                          }}
                          disabled={branchLoading || loading}
                          aria-label="Select document branch"
                          className="max-w-[170px] rounded-lg border border-[#e8e9e1] bg-white px-3 py-2 text-[11px] text-[#526052] outline-none"
                        >
                          <option value="main">Main document</option>

                          {branches.map((branch) => (
                            <option key={branch.id} value={branch.id}>
                              {branch.name}
                            </option>
                          ))}
                        </select>

                        <button
                          onClick={() =>
                            setShowBranchCreator(!showBranchCreator)
                          }
                          disabled={!baseRevisionId || branchLoading || loading}
                          className="flex items-center gap-1.5 rounded-lg border border-[#e8e9e1] px-3 py-2 text-[11px] font-medium text-[#637166] transition hover:bg-[#f4f6f1] disabled:opacity-50"
                        >
                          <Plus size={14} />
                          New branch
                        </button>

                        <button
                          onClick={() => {
                            setSourceBranchId("");
                            setTargetBranchId("");
                            setMergePreview(null);
                            setMergeContent("");
                            setMergeApproved(false);
                            setActiveTab("merge");
                          }}
                          disabled={
                            branches.length < 2 ||
                            branchLoading ||
                            loading
                          }
                          className="flex items-center gap-1.5 rounded-lg border border-[#dce8dd] bg-[#f5faf5] px-3 py-2 text-[11px] font-semibold text-[#315c49] transition hover:bg-[#eaf1eb] disabled:opacity-50"
                        >
                          <GitBranchIcon />
                          Compare & Merge
                        </button>

                        <button
                          onClick={() => setAssistantOpen(!assistantOpen)}
                          className="flex items-center gap-2 rounded-lg border border-[#e8e9e1] px-3 py-2 text-[11px] font-medium text-[#637166] transition hover:bg-[#f4f6f1]"
                        >
                          <Sparkles size={14} />
                          AI assistant
                        </button>

                        <button
                          onClick={() => {
                            if (activeBranch) {
                              void saveBranchRevision();
                            } else {
                              void saveDocument();
                            }
                          }}
                          disabled={
                            loading ||
                            branchLoading ||
                            !revision
                          }
                          className="flex items-center gap-2 rounded-lg bg-[#315c49] px-3.5 py-2 text-[11px] font-semibold text-white transition hover:bg-[#264a39] disabled:opacity-50"
                        >
                          {loading || branchLoading
                            ? "Saving..."
                            : "Save revision"}
                          <Check size={14} />
                        </button>
                      </div>
                    </div>

                    {/* Branch creation form */}
                    <AnimatePresence>
                      {showBranchCreator && (
                        <motion.div
                          initial={{ opacity: 0, height: 0 }}
                          animate={{ opacity: 1, height: "auto" }}
                          exit={{ opacity: 0, height: 0 }}
                          className="overflow-hidden border-b border-[#eceee8] bg-[#f7faf6] px-5 py-4"
                        >
                          <p className="mb-2 text-xs font-semibold text-[#354338]">
                            Create a new branch
                          </p>

                          <div className="flex flex-wrap gap-2">
                            <input
                              value={branchName}
                              onChange={(event) =>
                                setBranchName(event.target.value)
                              }
                              placeholder="e.g. Negotiation Draft"
                              maxLength={100}
                              className="min-w-0 flex-1 rounded-lg border border-[#e5e8df] bg-white px-3 py-2 text-xs outline-none focus:border-[#71947a]"
                            />

                            <button
                              onClick={() => void createBranch()}
                              disabled={
                                branchLoading ||
                                branchName.trim().length < 2
                              }
                              className="rounded-lg bg-[#315c49] px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
                            >
                              {branchLoading ? "Creating..." : "Create"}
                            </button>

                            <button
                              onClick={() => {
                                setShowBranchCreator(false);
                                setBranchName("");
                              }}
                              className="rounded-lg border border-[#e5e8df] px-3 py-2 text-xs text-[#687568]"
                            >
                              Cancel
                            </button>
                          </div>

                          <p className="mt-2 text-[10px] text-[#92998e]">
                            The new branch starts from the current main
                            document revision. Changes in the branch do not
                            modify the main document.
                          </p>
                        </motion.div>
                      )}
                    </AnimatePresence>

                    {/* Branch status */}
                    {activeBranch && (
                      <div className="flex items-center gap-2 border-b border-[#e8eee6] bg-[#f7faf6] px-5 py-2.5 text-[10px] text-[#52745b]">
                        <GitBranchIcon />
                        <span>
                          You are editing the{" "}
                          <strong>{activeBranch.name}</strong> branch.
                          Your changes are saved separately from the main
                          document.
                        </span>
                      </div>
                    )}

                    {/* Document tabs */}
                    <div className="flex items-center justify-between border-b border-[#eceee8] bg-[#fafbf8] px-5 py-2.5">
                      <div className="flex items-center gap-4">
                        <button
                          onClick={() => setActiveTab("editor")}
                          className={`text-[11px] font-semibold ${
                            activeTab === "editor"
                              ? "text-[#315c49]"
                              : "text-[#9ba196]"
                          }`}
                        >
                          Document
                        </button>

                        <button
                          onClick={() => setActiveTab("history")}
                          className={`text-[11px] font-semibold ${
                            activeTab === "history"
                              ? "text-[#315c49]"
                              : "text-[#9ba196]"
                          }`}
                        >
                          Revision history
                        </button>

                        <button
                          onClick={() => setActiveTab("merge")}
                          className={`text-[11px] font-semibold ${
                            activeTab === "merge"
                              ? "text-[#315c49]"
                              : "text-[#9ba196]"
                          }`}
                        >
                          Compare & Merge
                        </button>
                      </div>

                      <span className="flex items-center gap-1.5 text-[10px] text-[#92998e]">
                        <ShieldCheck size={12} />
                        Private document
                      </span>
                    </div>

                    {/* Main editor */}
                    {activeTab === "editor" ? (
                      <div className="bg-[#f8f9f5] p-3 sm:p-6">
                        <div className="mx-auto max-w-[800px] rounded-lg border border-[#eceee8] bg-white p-5 shadow-sm sm:p-9">
                          <div className="mb-7 border-b border-[#eceee8] pb-5">
                            <p className="text-[9px] font-semibold uppercase tracking-[0.17em] text-[#93a08f]">
                              Legal document · Working copy
                            </p>

                            <h3 className="mt-3 text-center font-serif text-lg font-semibold leading-7 text-[#354338]">
                              {documentTitle}
                            </h3>

                            <p className="mt-2 text-center text-[10px] text-[#a0a69d]">
                              {MATTER_ID}
                            </p>
                          </div>

                          <p className="mb-3 text-[10px] text-[#a0a69d]">
                            {activeBranch
                              ? "Edit this branch independently."
                              : "Select a passage to request an AI rewrite."}
                          </p>

                          <textarea
                            ref={editorRef}
                            value={content}
                            onChange={(event) =>
                              setContent(event.target.value)
                            }
                            spellCheck={false}
                            className="min-h-[520px] w-full resize-y border-0 bg-transparent p-0 font-serif text-[14px] leading-[2] text-[#414a40] outline-none focus:ring-0"
                            placeholder="Document content will appear here..."
                          />

                          <div className="mt-5 flex items-center justify-between border-t border-[#eceee8] pt-4 text-[9px] text-[#a0a69d]">
                            <span>VAIDH · DOCUMENT WORKSPACE</span>

                            <span>
                              {content.length.toLocaleString()} characters
                            </span>
                          </div>
                        </div>
                      </div>
                    ) : activeTab === "history" ? (
                      <div className="space-y-4 p-5 sm:p-7">
                        {history.map((item) => (
                          <div
                            key={item.id}
                            className="flex gap-4 rounded-xl border border-[#e8e9e1] p-4"
                          >
                            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#eaf1eb] text-[#52745b]">
                              <History size={16} />
                            </div>

                            <div className="min-w-0 flex-1">
                              <p className="text-sm font-semibold text-[#354338]">
                                Version {item.version_number}
                              </p>

                              <p className="mt-1 text-xs text-[#7f897d]">
                                {item.change_note || "Document revision"}
                              </p>

                              <p className="mt-2 text-[10px] text-[#a0a69d]">
                                {item.author || ""} ·{" "}
                                {formatDate(item.created_at)}
                              </p>
                            </div>
                          </div>
                        ))}

                        {history.length === 0 && (
                          <p className="text-sm text-[#92998e]">
                            No revision history available.
                          </p>
                        )}
                      </div>
                    ) : (
                      /* Merge workspace */
                      <div className="space-y-5 bg-[#f8f9f5] p-5 sm:p-7">
                        <div>
                          <h3 className="text-sm font-semibold text-[#354338]">
                            Branch comparison and merge
                          </h3>

                          <p className="mt-1 text-xs leading-5 text-[#92998e]">
                            Compare two branches using their common base
                            revision. Review differences, obtain partner
                            approval and complete the merge.
                          </p>
                        </div>

                        {/* Branch selectors */}
                        <div className="grid gap-4 sm:grid-cols-2">
                          <div>
                            <label className="mb-2 block text-[11px] font-semibold text-[#526052]">
                              Source branch
                            </label>

                            <select
                              value={sourceBranchId}
                              onChange={(event) => {
                                setSourceBranchId(event.target.value);
                                setMergePreview(null);
                                setMergeContent("");
                                setMergeApproved(false);
                              }}
                              className="w-full rounded-lg border border-[#e5e8df] bg-white px-3 py-3 text-xs outline-none"
                            >
                              <option value="">Select source branch</option>

                              {branches.map((branch) => (
                                <option key={branch.id} value={branch.id}>
                                  {branch.name}
                                </option>
                              ))}
                            </select>
                          </div>

                          <div>
                            <label className="mb-2 block text-[11px] font-semibold text-[#526052]">
                              Target branch
                            </label>

                            <select
                              value={targetBranchId}
                              onChange={(event) => {
                                setTargetBranchId(event.target.value);
                                setMergePreview(null);
                                setMergeContent("");
                                setMergeApproved(false);
                              }}
                              className="w-full rounded-lg border border-[#e5e8df] bg-white px-3 py-3 text-xs outline-none"
                            >
                              <option value="">Select target branch</option>

                              {branches.map((branch) => (
                                <option key={branch.id} value={branch.id}>
                                  {branch.name}
                                </option>
                              ))}
                            </select>
                          </div>
                        </div>

                        <button
                          onClick={() => void previewMerge()}
                          disabled={
                            mergeLoading ||
                            !sourceBranchId ||
                            !targetBranchId ||
                            sourceBranchId === targetBranchId
                          }
                          className="flex items-center justify-center gap-2 rounded-lg bg-[#315c49] px-4 py-3 text-xs font-semibold text-white transition hover:bg-[#264a39] disabled:opacity-50"
                        >
                          <GitBranchIcon />
                          {mergeLoading
                            ? "Generating preview..."
                            : "Generate merge preview"}
                        </button>

                        {mergePreview && (
                          <div className="space-y-5 border-t border-[#e5e8df] pt-5">
                            {/* Preview information */}
                            <div className="rounded-xl border border-[#dce8dd] bg-white p-4">
                              <div className="flex items-center justify-between gap-3">
                                <p className="text-xs font-semibold text-[#354338]">
                                  Merge preview
                                </p>

                                <span
                                  className={`rounded-full px-3 py-1 text-[9px] font-semibold ${
                                    mergePreview.status === "ready"
                                      ? "bg-[#eaf1eb] text-[#52745b]"
                                      : "bg-[#faf1df] text-[#94723b]"
                                  }`}
                                >
                                  {mergePreview.status === "ready"
                                    ? "No conflicts"
                                    : `${mergePreview.conflict_count} conflicts`}
                                </span>
                              </div>

                              <p className="mt-3 break-all text-[10px] leading-5 text-[#92998e]">
                                Source revision: {mergePreview.source_revision_id}
                              </p>

                              <p className="break-all text-[10px] leading-5 text-[#92998e]">
                                Target revision: {mergePreview.target_revision_id}
                              </p>

                              <p className="break-all text-[10px] leading-5 text-[#92998e]">
                                Common base: {mergePreview.base_revision_id}
                              </p>
                            </div>

                            {/* Conflict review */}
                            {mergePreview.conflicts.length > 0 && (
                              <div className="space-y-4">
                                <div>
                                  <h4 className="text-xs font-semibold text-[#8c713d]">
                                    Conflicts requiring review
                                  </h4>

                                  <p className="mt-1 text-[11px] leading-5 text-[#92998e]">
                                    Review the competing changes below. Edit
                                    the merged document manually to resolve
                                    each conflict.
                                  </p>
                                </div>

                                {mergePreview.conflicts.map((conflict, index) => (
                                  <div
                                    key={conflict.conflict_id}
                                    className="rounded-xl border border-[#e8e9e1] bg-white p-4"
                                  >
                                    <p className="mb-3 text-xs font-semibold text-[#354338]">
                                      Conflict {index + 1} · Lines{" "}
                                      {conflict.start_line}–
                                      {conflict.end_line}
                                    </p>

                                    <div className="space-y-3">
                                      <div>
                                        <p className="mb-1 text-[9px] font-semibold uppercase text-[#92998e]">
                                          Common base
                                        </p>

                                        <pre className="whitespace-pre-wrap rounded-lg bg-[#f7f8f5] p-3 text-[11px] leading-5 text-[#687568]">
                                          {conflict.base_text || "(No original text)"}
                                        </pre>
                                      </div>

                                      <div>
                                        <p className="mb-1 text-[9px] font-semibold uppercase text-[#52745b]">
                                          Target branch
                                        </p>

                                        <pre className="whitespace-pre-wrap rounded-lg bg-[#f0f6f0] p-3 text-[11px] leading-5 text-[#435849]">
                                          {conflict.target_text || "(Deleted)"}
                                        </pre>
                                      </div>

                                      <div>
                                        <p className="mb-1 text-[9px] font-semibold uppercase text-[#94723b]">
                                          Source branch
                                        </p>

                                        <pre className="whitespace-pre-wrap rounded-lg bg-[#faf6ec] p-3 text-[11px] leading-5 text-[#776642]">
                                          {conflict.source_text || "(Deleted)"}
                                        </pre>
                                      </div>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            )}

                            {/* Final merged content */}
                            <div>
                              <label className="mb-2 block text-xs font-semibold text-[#354338]">
                                Final merged content
                              </label>

                              <p className="mb-2 text-[10px] leading-5 text-[#92998e]">
                                {mergePreview.conflict_count > 0
                                  ? "The editor starts with the target branch content. Incorporate the required source changes and resolve all conflicts before approval."
                                  : "Review the automatically generated merge result before approval."}
                              </p>

                              <textarea
                                value={mergeContent}
                                onChange={(event) => {
                                  setMergeContent(event.target.value);
                                  setMergeApproved(false);
                                }}
                                spellCheck={false}
                                className="min-h-[350px] w-full resize-y rounded-xl border border-[#e5e8df] bg-white p-4 font-serif text-xs leading-7 text-[#414a40] outline-none focus:border-[#71947a]"
                              />
                            </div>

                            {/* Resolution note */}
                            <div>
                              <label className="mb-2 block text-xs font-semibold text-[#354338]">
                                Resolution note
                              </label>

                              <input
                                value={resolutionNote}
                                onChange={(event) =>
                                  setResolutionNote(event.target.value)
                                }
                                maxLength={500}
                                minLength={3}
                                className="w-full rounded-lg border border-[#e5e8df] bg-white px-3 py-3 text-xs outline-none focus:border-[#71947a]"
                              />
                            </div>

                            {/* Approval and completion */}
                            <div className="rounded-xl border border-[#e8e9e1] bg-white p-4">
                              <p className="text-xs font-semibold text-[#354338]">
                                Partner review required
                              </p>

                              <p className="mt-1 text-[11px] leading-5 text-[#92998e]">
                                A partner must approve the merge before it can
                                be completed. Approval is tied to the exact
                                source and target revisions.
                              </p>

                              <div className="mt-4 flex flex-wrap gap-2">
                                <button
                                  onClick={() => void approveMerge()}
                                  disabled={
                                    mergeLoading ||
                                    mergeApproved ||
                                    mergeContent.trim().length === 0
                                  }
                                  className="rounded-lg bg-[#315c49] px-4 py-2.5 text-[11px] font-semibold text-white disabled:opacity-50"
                                >
                                  {mergeApproved
                                    ? "Approved"
                                    : "Approve merge"}
                                </button>

                                <button
                                  onClick={() => void rejectMerge()}
                                  disabled={mergeLoading}
                                  className="rounded-lg border border-[#eadcda] px-4 py-2.5 text-[11px] font-semibold text-[#a15f56] disabled:opacity-50"
                                >
                                  Reject merge
                                </button>

                                <button
                                  onClick={() => void resolveMerge()}
                                  disabled={
                                    mergeLoading ||
                                    !mergeApproved ||
                                    mergeContent.trim().length === 0 ||
                                    resolutionNote.trim().length < 3
                                  }
                                  className="rounded-lg border border-[#dce8dd] bg-[#f0f6f0] px-4 py-2.5 text-[11px] font-semibold text-[#315c49] disabled:opacity-50"
                                >
                                  {mergeLoading
                                    ? "Processing..."
                                    : "Complete merge"}
                                </button>
                              </div>

                              {mergeApproved && (
                                <p className="mt-3 text-[10px] text-[#52745b]">
                                  Partner approval recorded. You can now
                                  complete the merge.
                                </p>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>

                {/* AI assistant */}
                <AnimatePresence initial={false}>
                  {assistantOpen && (
                    <motion.aside
                      initial={reduceMotion ? false : { opacity: 0, x: 18 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: 18 }}
                      transition={transition}
                      className="soft-shadow overflow-hidden rounded-2xl border border-[#e8e9e1] bg-white xl:sticky xl:top-5"
                    >
                      <div className="border-b border-[#e8e9e1] bg-[#fbfcf9] p-5">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2.5">
                            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#e6efe7] text-[#52745b]">
                              <Sparkles size={18} />
                            </div>

                            <div>
                              <p className="text-sm font-semibold text-[#344238]">
                                Vaidh AI
                              </p>

                              <p className="text-[10px] text-[#9ba196]">
                                Document intelligence
                              </p>
                            </div>
                          </div>

                          <button
                            onClick={() => setAssistantOpen(false)}
                            className="rounded-lg p-2 text-[#92998e] hover:bg-[#edf0e9]"
                            title="Close assistant"
                          >
                            <X size={16} />
                          </button>
                        </div>
                      </div>

                      <div className="p-5">
                        <div className="mb-5 rounded-xl border border-[#e8eee6] bg-[#f7faf6] p-4">
                          <div className="mb-2 flex items-center gap-2 text-[#52745b]">
                            <BookOpen size={14} />

                            <span className="text-[10px] font-semibold uppercase tracking-[0.12em]">
                              Selected-text rewrite
                            </span>
                          </div>

                          <p className="text-xs leading-5 text-[#758174]">
                            Select text in the document, describe the change
                            you need and review the AI proposal before applying
                            it.
                          </p>
                        </div>

                        {activeBranch ? (
                          <div className="rounded-xl border border-[#e9e8d9] bg-[#faf9f1] p-4">
                            <p className="text-xs font-semibold text-[#887c4e]">
                              AI rewrite unavailable in branch mode
                            </p>

                            <p className="mt-2 text-[11px] leading-5 text-[#92896b]">
                              The current AI workflow operates on the main
                              document. Switch back to the main document to
                              generate and review AI proposals.
                            </p>
                          </div>
                        ) : (
                          <>
                            <label className="mb-2 block text-[11px] font-semibold text-[#526052]">
                              Your instruction
                            </label>

                            <textarea
                              value={instruction}
                              onChange={(event) =>
                                setInstruction(event.target.value)
                              }
                              rows={5}
                              className="w-full resize-y rounded-xl border border-[#e5e8df] bg-[#fafbf8] p-3 text-xs leading-6 text-[#465448] outline-none transition focus:border-[#71947a]"
                            />

                            <button
                              onClick={generateProposal}
                              disabled={
                                generating || loading || !revision
                              }
                              className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-[#315c49] px-4 py-3 text-xs font-semibold text-white transition hover:bg-[#264a39] disabled:opacity-50"
                            >
                              {generating ? (
                                <>
                                  <motion.span
                                    animate={{ rotate: 360 }}
                                    transition={{
                                      repeat: Infinity,
                                      duration: 1.3,
                                      ease: "linear",
                                    }}
                                  >
                                    <Sparkles size={15} />
                                  </motion.span>

                                  Gemma is working...
                                </>
                              ) : (
                                <>
                                  <Sparkles size={15} />
                                  Generate proposal
                                  <ArrowRight size={14} />
                                </>
                              )}
                            </button>
                          </>
                        )}

                        {generating && (
                          <motion.div
                            initial={{ opacity: 0 }}
                            animate={{ opacity: 1 }}
                            className="mt-4 rounded-xl border border-[#e9e8d9] bg-[#faf9f1] p-3"
                          >
                            <div className="flex items-center justify-between text-[10px] text-[#887c4e]">
                              <span>Generating with Gemma 3 4B</span>
                              <span>In progress</span>
                            </div>

                            <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-[#ece9d9]">
                              <motion.div
                                className="h-full w-1/3 rounded-full bg-[#9e986c]"
                                animate={{ x: ["-100%", "300%"] }}
                                transition={{
                                  repeat: Infinity,
                                  duration: 1.6,
                                  ease: "easeInOut",
                                }}
                              />
                            </div>

                            <p className="mt-2 text-[10px] leading-5 text-[#92896b]">
                              AI generation is running. This may take up to
                              two minutes.
                            </p>
                          </motion.div>
                        )}

                        <AnimatePresence mode="wait">
                          {proposal && !activeBranch && (
                            <motion.div
                              key={proposal.proposal_id}
                              initial={{ opacity: 0, y: 15 }}
                              animate={{ opacity: 1, y: 0 }}
                              exit={{ opacity: 0, y: 8 }}
                              transition={transition}
                              className="mt-5"
                            >
                              <div className="mb-3 flex items-center justify-between">
                                <p className="text-xs font-semibold text-[#354338]">
                                  Review proposal
                                </p>

                                <span className="rounded-full bg-[#f4edda] px-2.5 py-1 text-[9px] font-semibold capitalize text-[#8b7540]">
                                  {proposal.status}
                                </span>
                              </div>

                              <div className="space-y-3">
                                <div>
                                  <p className="mb-1.5 text-[9px] font-semibold uppercase tracking-[0.12em] text-[#92998e]">
                                    Original text
                                  </p>

                                  <div className="rounded-xl border border-[#e8e9e1] bg-[#fafbf8] p-3 text-xs leading-6 text-[#6d776c]">
                                    {proposal.original_text}
                                  </div>
                                </div>

                                <div>
                                  <p className="mb-1.5 text-[9px] font-semibold uppercase tracking-[0.12em] text-[#52745b]">
                                    Proposed rewrite
                                  </p>

                                  <div className="rounded-xl border border-[#dce8dd] bg-[#f5faf5] p-3 text-xs leading-6 text-[#435849]">
                                    {proposal.proposed_text}
                                  </div>
                                </div>
                              </div>

                              <p className="mt-3 text-[10px] leading-5 text-[#999f94]">
                                Review the legal meaning carefully. Accepting
                                creates a new document revision.
                              </p>

                              <div className="mt-4 grid grid-cols-2 gap-2">
                                <button
                                  onClick={acceptProposal}
                                  disabled={loading}
                                  className="flex items-center justify-center gap-1.5 rounded-lg bg-[#315c49] px-3 py-2.5 text-[10px] font-semibold text-white transition hover:bg-[#264a39] disabled:opacity-50"
                                >
                                  <Check size={13} />
                                  Accept
                                </button>

                                <button
                                  onClick={rejectProposal}
                                  disabled={loading}
                                  className="flex items-center justify-center gap-1.5 rounded-lg border border-[#eadcda] bg-white px-3 py-2.5 text-[10px] font-semibold text-[#a15f56] transition hover:bg-[#fbf3f1] disabled:opacity-50"
                                >
                                  <X size={13} />
                                  Reject
                                </button>
                              </div>
                            </motion.div>
                          )}
                        </AnimatePresence>

                        {!proposal && !generating && !activeBranch && (
                          <div className="mt-6 border-t border-[#eceee8] pt-4">
                            <div className="flex items-center gap-2 text-[#9ba196]">
                              <MessageSquare size={14} />

                              <p className="text-[10px] font-medium">
                                Review before applying
                              </p>
                            </div>

                            <p className="mt-2 text-[10px] leading-5 text-[#a0a69d]">
                              AI suggestions are proposals, not automatic
                              document changes. Your approval is required.
                            </p>
                          </div>
                        )}
                      </div>
                    </motion.aside>
                  )}
                </AnimatePresence>
              </motion.div>
            )}
          </div>
        </div>

        <footer className="flex h-9 shrink-0 items-center justify-between border-t border-[#e8e9e1] bg-[#fbfcf9] px-5 text-[9px] text-[#9ba196]">
          <span>VAIDH · Legal collaboration workspace</span>

          <span className="flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-[#6c9a72]" />
            Local AI powered by Gemma 3 4B
          </span>
        </footer>
      </section>
    </main>
  );
}

// Small inline branch icon.
function GitBranchIcon() {
  return (
    <svg
      width="13"
      height="13"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="6" cy="3" r="2" />
      <circle cx="18" cy="6" r="2" />
      <circle cx="6" cy="21" r="2" />
      <path d="M6 5v14" />
      <path d="M18 8a6 6 0 0 1-6 6H6" />
    </svg>
  );
}
