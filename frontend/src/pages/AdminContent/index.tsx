import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { useEffect, useMemo, useState } from "react";
import {
  contentMediaSrc,
  createContent,
  deleteContent,
  listAdminContent,
  seedDemoContent,
  updateContent,
  uploadContentCover,
  type ContentKind,
  type ContentPayload,
  type ContentPost,
} from "../../api/content";
import { RichHtmlEditor } from "../../components/RichHtmlEditor";
import { SafeHtml } from "../../components/SafeHtml";
import Button from "../../components/ui/Button";
import PageHeader from "../../components/ui/PageHeader";
import { formatDateTime } from "../../utils/dateFormat";

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Xəta baş verdi.";
}

const KIND_LABEL: Record<ContentKind, string> = {
  blog: "Xəbər",
  announcement: "Elan",
  promo: "Reklam",
};

const KIND_TONE: Record<ContentKind, string> = {
  blog: "bg-sky-50 text-sky-800 ring-sky-200",
  announcement: "bg-amber-50 text-amber-900 ring-amber-200",
  promo: "bg-violet-50 text-violet-800 ring-violet-200",
};

const emptyForm: ContentPayload = {
  kind: "blog",
  title: "",
  summary: "",
  body: "",
  badge: "",
  cover_image_url: "",
  cta_label: "",
  cta_url: "",
  is_published: true,
  is_pinned: false,
  sort_order: 0,
  send_push: true,
};

function stripHtml(html: string): string {
  return html
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

type EditorMode = "closed" | "create" | "edit";

export default function AdminContentPage() {
  const qc = useQueryClient();
  const [kindFilter, setKindFilter] = useState<ContentKind | "">("");
  const [statusFilter, setStatusFilter] = useState<"all" | "yes" | "no">("all");
  const [pinnedOnly, setPinnedOnly] = useState(false);
  const [searchInput, setSearchInput] = useState("");
  const [searchQ, setSearchQ] = useState("");
  const [mode, setMode] = useState<EditorMode>("closed");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState<ContentPayload>(emptyForm);
  const [preview, setPreview] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [coverUploading, setCoverUploading] = useState(false);
  const [coverError, setCoverError] = useState<string | null>(null);

  useEffect(() => {
    const t = window.setTimeout(() => setSearchQ(searchInput.trim()), 320);
    return () => window.clearTimeout(t);
  }, [searchInput]);

  const listParams = useMemo(
    () => ({
      kind: kindFilter || undefined,
      q: searchQ || undefined,
      published: statusFilter,
      pinned: pinnedOnly ? true : undefined,
    }),
    [kindFilter, searchQ, statusFilter, pinnedOnly]
  );

  const listQ = useQuery({
    queryKey: ["admin-content", listParams],
    queryFn: () => listAdminContent(listParams),
    placeholderData: keepPreviousData,
  });

  const allQ = useQuery({
    queryKey: ["admin-content", "stats"],
    queryFn: () => listAdminContent(),
  });

  const rows = listQ.data ?? [];
  const allRows = allQ.data ?? [];

  const stats = useMemo(() => {
    const total = allRows.length;
    const published = allRows.filter((r) => r.is_published).length;
    const drafts = total - published;
    const pinned = allRows.filter((r) => r.is_pinned).length;
    const byKind = {
      blog: allRows.filter((r) => r.kind === "blog").length,
      announcement: allRows.filter((r) => r.kind === "announcement").length,
      promo: allRows.filter((r) => r.kind === "promo").length,
    };
    return { total, published, drafts, pinned, byKind };
  }, [allRows]);

  const invalidate = async () => {
    await qc.invalidateQueries({ queryKey: ["admin-content"] });
  };

  const saveMut = useMutation({
    mutationFn: async () => {
      const payload: ContentPayload = {
        ...form,
        title: form.title.trim(),
        summary: form.summary?.trim() || null,
        body: form.body ?? "",
        badge: form.badge?.trim() || null,
        cover_image_url: form.cover_image_url?.trim() || null,
        cta_label: form.cta_label?.trim() || null,
        cta_url: form.cta_url?.trim() || null,
      };
      if (editingId) return updateContent(editingId, payload);
      return createContent(payload);
    },
    onSuccess: async (row) => {
      setMode("edit");
      setEditingId(row.id);
      setSelectedId(row.id);
      await invalidate();
    },
  });

  const deleteMut = useMutation({
    mutationFn: deleteContent,
    onSuccess: async (_, id) => {
      if (editingId === id) closeEditor();
      if (selectedId === id) setSelectedId(null);
      await invalidate();
    },
  });

  const quickMut = useMutation({
    mutationFn: ({ id, patch }: { id: number; patch: Partial<ContentPayload> }) =>
      updateContent(id, patch),
    onSuccess: async () => {
      await invalidate();
    },
  });

  const seedMut = useMutation({
    mutationFn: seedDemoContent,
    onSuccess: async () => {
      await invalidate();
    },
  });

  const closeEditor = () => {
    setMode("closed");
    setEditingId(null);
    setForm(emptyForm);
    setPreview(false);
    setCoverError(null);
  };

  const openCreate = () => {
    setMode("create");
    setEditingId(null);
    setSelectedId(null);
    const kind = (kindFilter as ContentKind) || "blog";
    setForm({
      ...emptyForm,
      kind,
      send_push: kind !== "promo",
    });
    setPreview(false);
    setCoverError(null);
  };

  const startEdit = (row: ContentPost) => {
    setMode("edit");
    setEditingId(row.id);
    setSelectedId(row.id);
    setPreview(false);
    setCoverError(null);
    setForm({
      kind: (row.kind as ContentKind) || "blog",
      title: row.title,
      summary: row.summary ?? "",
      body: row.body,
      badge: row.badge ?? "",
      cover_image_url: row.cover_image_url ?? "",
      cta_label: row.cta_label ?? "",
      cta_url: row.cta_url ?? "",
      is_published: row.is_published,
      is_pinned: row.is_pinned,
      sort_order: row.sort_order,
      send_push: row.kind !== "promo",
    });
  };

  const onCoverFile = async (file: File | null) => {
    if (!file) return;
    setCoverError(null);
    setCoverUploading(true);
    try {
      const res = await uploadContentCover(file);
      setForm((f) => ({ ...f, cover_image_url: res.url }));
    } catch (e) {
      setCoverError(errMsg(e));
    } finally {
      setCoverUploading(false);
    }
  };

  const editorOpen = mode !== "closed";

  return (
    <div className="page-container space-y-5">
      <PageHeader
        title="Məzmun idarəsi"
        subtitle="Xəbərlər, elanlar və reklamlar — şagird app feed-i. Axtarış, filtr və zəngin mətn redaktoru."
        action={
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={seedMut.isPending || stats.total > 0}
              onClick={() => {
                if (window.confirm("Demo məzmun əlavə edilsin? (yalnız cədvəl boşdursa)")) {
                  seedMut.mutate();
                }
              }}
            >
              Demo yüklə
            </Button>
            <Button type="button" size="sm" onClick={openCreate}>
              + Yeni yazı
            </Button>
          </div>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Ümumi", value: stats.total, hint: `${stats.byKind.blog} xəbər · ${stats.byKind.announcement} elan · ${stats.byKind.promo} reklam` },
          { label: "Yayımlanıb", value: stats.published, hint: "App-də görünür" },
          { label: "Qaralama", value: stats.drafts, hint: "Gizli" },
          { label: "Sabitlənmiş", value: stats.pinned, hint: "Yuxarıda saxlanılır" },
        ].map((s) => (
          <div
            key={s.label}
            className="rounded-2xl border border-slate-200/80 bg-white px-4 py-3 shadow-sm"
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{s.label}</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{s.value}</p>
            <p className="mt-0.5 truncate text-xs text-slate-500">{s.hint}</p>
          </div>
        ))}
      </div>

      <div className="rounded-2xl border border-slate-200/80 bg-white p-3 shadow-sm sm:p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
          <div className="min-w-0 flex-1">
            <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">
              Axtarış
            </label>
            <input
              className="w-full rounded-xl border border-slate-200 bg-slate-50/80 px-3 py-2.5 text-sm text-slate-900 outline-none ring-brand/20 placeholder:text-slate-400 focus:border-brand focus:bg-white focus:ring-2"
              placeholder="Başlıq, mətn, badge…"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:w-auto">
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">
                Növ
              </label>
              <select
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm"
                value={kindFilter}
                onChange={(e) => setKindFilter(e.target.value as ContentKind | "")}
              >
                <option value="">Hamısı</option>
                <option value="blog">Xəbər</option>
                <option value="announcement">Elan</option>
                <option value="promo">Reklam</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">
                Status
              </label>
              <select
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as "all" | "yes" | "no")}
              >
                <option value="all">Hamısı</option>
                <option value="yes">Yayımlanıb</option>
                <option value="no">Qaralama</option>
              </select>
            </div>
            <div className="col-span-2 flex items-end sm:col-span-1">
              <label className="flex h-[42px] w-full cursor-pointer items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-sm text-slate-700">
                <input
                  type="checkbox"
                  className="rounded border-slate-300"
                  checked={pinnedOnly}
                  onChange={(e) => setPinnedOnly(e.target.checked)}
                />
                Yalnız pin
              </label>
            </div>
          </div>
        </div>
        {(searchQ || kindFilter || statusFilter !== "all" || pinnedOnly) && (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>
              {listQ.isFetching ? "Yenilənir…" : `${rows.length} nəticə`}
            </span>
            <button
              type="button"
              className="font-semibold text-brand hover:underline"
              onClick={() => {
                setSearchInput("");
                setSearchQ("");
                setKindFilter("");
                setStatusFilter("all");
                setPinnedOnly(false);
              }}
            >
              Filtrləri sıfırla
            </button>
          </div>
        )}
      </div>

      <div
        className={`grid gap-4 ${editorOpen ? "xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]" : ""}`}
      >
        <section className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-900">Yazılar</h2>
            <span className="text-xs tabular-nums text-slate-500">{rows.length}</span>
          </div>

          {listQ.isLoading ? (
            <p className="px-4 py-10 text-center text-sm text-slate-500">Yüklənir…</p>
          ) : rows.length === 0 ? (
            <div className="px-4 py-12 text-center">
              <p className="text-sm font-medium text-slate-800">Nəticə tapılmadı</p>
              <p className="mt-1 text-xs text-slate-500">
                Filtrləri dəyişin və ya yeni yazı əlavə edin.
              </p>
              <Button type="button" size="sm" className="mt-4" onClick={openCreate}>
                Yeni yazı
              </Button>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="bg-slate-50/90 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-2.5">ID</th>
                    <th className="px-3 py-2.5">Başlıq</th>
                    <th className="px-3 py-2.5">Növ</th>
                    <th className="px-3 py-2.5">Status</th>
                    <th className="px-3 py-2.5">Tarix</th>
                    <th className="px-3 py-2.5 text-right">Əməliyyat</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.map((row) => {
                    const kind = (row.kind as ContentKind) || "blog";
                    const active = selectedId === row.id || editingId === row.id;
                    return (
                      <tr
                        key={row.id}
                        className={`group transition ${
                          active ? "bg-brand/5" : "hover:bg-slate-50/80"
                        }`}
                      >
                        <td className="px-3 py-2.5 tabular-nums text-slate-500">{row.id}</td>
                        <td className="max-w-[280px] px-3 py-2.5">
                          <button
                            type="button"
                            className="w-full text-left"
                            onClick={() => startEdit(row)}
                          >
                            <div className="flex items-center gap-1.5">
                              {row.is_pinned ? (
                                <span className="text-[10px] font-bold uppercase text-indigo-600">
                                  pin
                                </span>
                              ) : null}
                              <span className="truncate font-semibold text-slate-900">
                                {row.title}
                              </span>
                            </div>
                            {row.summary || row.body ? (
                              <p className="mt-0.5 truncate text-xs text-slate-500">
                                {row.summary || stripHtml(row.body).slice(0, 80)}
                              </p>
                            ) : null}
                          </button>
                        </td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${KIND_TONE[kind] ?? "bg-slate-50 text-slate-700 ring-slate-200"}`}
                          >
                            {KIND_LABEL[kind] ?? row.kind}
                          </span>
                        </td>
                        <td className="px-3 py-2.5">
                          <button
                            type="button"
                            disabled={quickMut.isPending}
                            title="Yayımlama statusunu dəyiş"
                            onClick={() =>
                              quickMut.mutate({
                                id: row.id,
                                patch: { is_published: !row.is_published },
                              })
                            }
                            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                              row.is_published
                                ? "bg-emerald-50 text-emerald-800"
                                : "bg-amber-50 text-amber-800"
                            }`}
                          >
                            {row.is_published ? "Canlı" : "Qaralama"}
                          </button>
                        </td>
                        <td className="whitespace-nowrap px-3 py-2.5 text-xs text-slate-500">
                          {formatDateTime(row.published_at || row.created_at)}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex justify-end gap-1 opacity-80 group-hover:opacity-100">
                            <button
                              type="button"
                              className="rounded-lg px-2 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                              onClick={() => startEdit(row)}
                            >
                              Redaktə
                            </button>
                            <button
                              type="button"
                              className="rounded-lg px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                              disabled={quickMut.isPending}
                              onClick={() =>
                                quickMut.mutate({
                                  id: row.id,
                                  patch: { is_pinned: !row.is_pinned },
                                })
                              }
                            >
                              {row.is_pinned ? "Pin off" : "Pin"}
                            </button>
                            <button
                              type="button"
                              className="rounded-lg px-2 py-1 text-xs font-semibold text-red-700 hover:bg-red-50"
                              onClick={() => {
                                if (window.confirm(`«${row.title}» silinsin?`)) {
                                  deleteMut.mutate(row.id);
                                }
                              }}
                            >
                              Sil
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {editorOpen ? (
          <section className="flex flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
            <div className="sticky top-0 z-10 flex flex-wrap items-center gap-2 border-b border-slate-100 bg-white/95 px-4 py-3 backdrop-blur">
              <div className="min-w-0 flex-1">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {mode === "edit" ? `Redaktə #${editingId}` : "Yeni yazı"}
                </p>
                <p className="truncate text-sm font-semibold text-slate-900">
                  {form.title.trim() || "Başlıqsız"}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => setPreview((p) => !p)}
                >
                  {preview ? "Redaktor" : "Önbaxış"}
                </Button>
                <Button type="button" variant="secondary" size="sm" onClick={closeEditor}>
                  Bağla
                </Button>
                <Button
                  type="button"
                  size="sm"
                  disabled={saveMut.isPending || !form.title.trim()}
                  onClick={() => saveMut.mutate()}
                >
                  {saveMut.isPending ? "Saxlanılır…" : mode === "edit" ? "Yenilə" : "Dərc et"}
                </Button>
              </div>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-4">
              {preview ? (
                <article className="space-y-3 rounded-xl border border-slate-100 bg-slate-50/50 p-4">
                  <div className="flex flex-wrap gap-2">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${KIND_TONE[form.kind]}`}
                    >
                      {KIND_LABEL[form.kind]}
                    </span>
                    {form.badge ? (
                      <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600 ring-1 ring-slate-200">
                        {form.badge}
                      </span>
                    ) : null}
                  </div>
                  <h3 className="text-xl font-semibold text-slate-900">{form.title || "Başlıq"}</h3>
                  {form.summary ? <p className="text-sm text-slate-600">{form.summary}</p> : null}
                  {form.cover_image_url ? (
                    <img
                      src={contentMediaSrc(form.cover_image_url)}
                      alt=""
                      className="max-h-48 w-full rounded-xl object-cover"
                    />
                  ) : null}
                  <SafeHtml html={form.body || "<p></p>"} className="text-slate-800" />
                </article>
              ) : (
                <>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-600">Növ</label>
                      <select
                        className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                        value={form.kind}
                        onChange={(e) =>
                          setForm((f) => ({ ...f, kind: e.target.value as ContentKind }))
                        }
                      >
                        <option value="blog">Xəbər</option>
                        <option value="announcement">Elan</option>
                        <option value="promo">Reklam</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-600">Badge</label>
                      <input
                        className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                        value={form.badge ?? ""}
                        onChange={(e) => setForm((f) => ({ ...f, badge: e.target.value }))}
                        placeholder="Yenilik, Kampaniya…"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-xs font-semibold text-slate-600">
                        Başlıq *
                      </label>
                      <input
                        className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-medium"
                        value={form.title}
                        onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
                        placeholder="Yazının başlığı"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-xs font-semibold text-slate-600">
                        Qısa mətn (feed kartı)
                      </label>
                      <input
                        className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                        value={form.summary ?? ""}
                        onChange={(e) => setForm((f) => ({ ...f, summary: e.target.value }))}
                        placeholder="1–2 cümləlik xülasə"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="mb-1.5 block text-xs font-semibold text-slate-600">
                        Örtük şəkli
                      </label>
                      <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50/60">
                        {form.cover_image_url ? (
                          <div className="relative">
                            <img
                              src={contentMediaSrc(form.cover_image_url)}
                              alt="Örtük"
                              className="max-h-52 w-full object-cover"
                            />
                            <div className="absolute inset-x-0 bottom-0 flex flex-wrap gap-2 bg-gradient-to-t from-black/55 to-transparent p-3 pt-10">
                              <label className="cursor-pointer rounded-lg bg-white/95 px-3 py-1.5 text-xs font-semibold text-slate-800 shadow-sm hover:bg-white">
                                {coverUploading ? "Yüklənir…" : "Dəyiş"}
                                <input
                                  type="file"
                                  accept="image/png,image/jpeg,image/webp,image/gif"
                                  className="hidden"
                                  disabled={coverUploading}
                                  onChange={(e) => {
                                    void onCoverFile(e.target.files?.[0] ?? null);
                                    e.target.value = "";
                                  }}
                                />
                              </label>
                              <button
                                type="button"
                                className="rounded-lg bg-white/95 px-3 py-1.5 text-xs font-semibold text-red-700 shadow-sm hover:bg-white"
                                disabled={coverUploading}
                                onClick={() =>
                                  setForm((f) => ({ ...f, cover_image_url: "" }))
                                }
                              >
                                Sil
                              </button>
                            </div>
                          </div>
                        ) : (
                          <label className="flex cursor-pointer flex-col items-center justify-center gap-2 px-4 py-10 text-center">
                            <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-slate-500 shadow-sm ring-1 ring-slate-200">
                              <svg
                                viewBox="0 0 24 24"
                                className="h-6 w-6"
                                fill="none"
                                stroke="currentColor"
                                strokeWidth="1.75"
                                aria-hidden
                              >
                                <path
                                  strokeLinecap="round"
                                  strokeLinejoin="round"
                                  d="M4 7h3l1.5-2h7L17 7h3a1 1 0 011 1v10a1 1 0 01-1 1H4a1 1 0 01-1-1V8a1 1 0 011-1z"
                                />
                                <circle cx="12" cy="13" r="3.25" />
                              </svg>
                            </span>
                            <span className="text-sm font-semibold text-slate-800">
                              {coverUploading ? "Yüklənir…" : "Şəkil yüklə"}
                            </span>
                            <span className="text-xs text-slate-500">
                              PNG, JPEG, WEBP və ya GIF · max 5 MB
                            </span>
                            <input
                              type="file"
                              accept="image/png,image/jpeg,image/webp,image/gif"
                              className="hidden"
                              disabled={coverUploading}
                              onChange={(e) => {
                                void onCoverFile(e.target.files?.[0] ?? null);
                                e.target.value = "";
                              }}
                            />
                          </label>
                        )}
                      </div>
                      {coverError ? (
                        <p className="mt-1.5 text-xs text-red-600">{coverError}</p>
                      ) : null}
                    </div>
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-600">
                      Tam mətn
                    </label>
                    <RichHtmlEditor
                      key={editingId ?? "new"}
                      value={form.body ?? ""}
                      onChange={(html) => setForm((f) => ({ ...f, body: html }))}
                      placeholder="Xəbər mətnini yazın və ya Word-dən yapışdırın…"
                      minHeightClass="min-h-[220px]"
                    />
                  </div>

                  {form.kind === "promo" ? (
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-600">
                          CTA yazısı
                        </label>
                        <input
                          className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                          value={form.cta_label ?? ""}
                          onChange={(e) => setForm((f) => ({ ...f, cta_label: e.target.value }))}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-600">
                          CTA link
                        </label>
                        <input
                          className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                          value={form.cta_url ?? ""}
                          onChange={(e) => setForm((f) => ({ ...f, cta_url: e.target.value }))}
                          placeholder="/exams və ya https://…"
                        />
                      </div>
                    </div>
                  ) : null}

                  <div className="flex flex-wrap gap-4 rounded-xl border border-slate-100 bg-slate-50/60 px-3 py-3">
                    <label className="flex items-center gap-2 text-sm text-slate-700">
                      <input
                        type="checkbox"
                        className="rounded border-slate-300"
                        checked={!!form.is_published}
                        onChange={(e) =>
                          setForm((f) => ({ ...f, is_published: e.target.checked }))
                        }
                      />
                      Yayımlanıb
                    </label>
                    <label className="flex items-center gap-2 text-sm text-slate-700">
                      <input
                        type="checkbox"
                        className="rounded border-slate-300"
                        checked={!!form.is_pinned}
                        onChange={(e) => setForm((f) => ({ ...f, is_pinned: e.target.checked }))}
                      />
                      Sabitlə (pin)
                    </label>
                    <label className="flex items-center gap-2 text-sm text-slate-700">
                      <input
                        type="checkbox"
                        className="rounded border-slate-300"
                        checked={!!form.send_push}
                        disabled={!form.is_published}
                        onChange={(e) =>
                          setForm((f) => ({ ...f, send_push: e.target.checked }))
                        }
                      />
                      Şagirdlərə push göndər
                    </label>
                    <div className="flex items-center gap-2 text-sm text-slate-700">
                      <span className="text-xs font-semibold text-slate-500">Sıra</span>
                      <input
                        type="number"
                        className="w-20 rounded-lg border border-slate-200 px-2 py-1 text-sm"
                        value={form.sort_order ?? 0}
                        onChange={(e) =>
                          setForm((f) => ({
                            ...f,
                            sort_order: Number(e.target.value) || 0,
                          }))
                        }
                      />
                    </div>
                  </div>
                </>
              )}

              {saveMut.isError ? (
                <p className="text-sm text-red-600">{errMsg(saveMut.error)}</p>
              ) : null}
              {seedMut.isError ? (
                <p className="text-sm text-red-600">{errMsg(seedMut.error)}</p>
              ) : null}
            </div>
          </section>
        ) : null}
      </div>
    </div>
  );
}
