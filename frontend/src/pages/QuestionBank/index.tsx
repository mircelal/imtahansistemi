import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  bulkDeleteBankQuestions,
  deleteBankQuestion,
  listBankSubjects,
  listQuestionBank,
  updateBankQuestion,
  type BankQuestion
} from "../../api/questionBank";
import { getApiErrorMessage } from "../../api/answerSheets";
import Button from "../../components/ui/Button";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";
import { plainTextFromHtml } from "../../utils/html";
import { useAuthStore } from "../../store/authStore";
import SubjectsModal from "./SubjectsModal";
import { diffLabels, inputClass, qtypeLabel } from "./shared";

export default function QuestionBankPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const canEdit = user?.role === "admin" || user?.role === "manager" || user?.role === "operator";

  const [filterSubjectId, setFilterSubjectId] = useState<number | "">("");
  const [filterDiff, setFilterDiff] = useState("");
  const [filterSearch, setFilterSearch] = useState("");
  const [searchDraft, setSearchDraft] = useState("");
  const [page, setPage] = useState(0);
  const pageSize = 50;
  const [subjectsOpen, setSubjectsOpen] = useState(false);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [selectAllMatching, setSelectAllMatching] = useState(false);
  const [bulkMsg, setBulkMsg] = useState<{ text: string; tone: "ok" | "err" } | null>(null);
  const selectAllRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const t = window.setTimeout(() => {
      setFilterSearch(searchDraft);
      setPage(0);
    }, 300);
    return () => window.clearTimeout(t);
  }, [searchDraft]);

  const subjectsQuery = useQuery({
    queryKey: ["bank-subjects"],
    queryFn: () => listBankSubjects(false),
    enabled: canEdit
  });

  const params = useMemo(
    () => ({
      subject_id: filterSubjectId === "" ? undefined : Number(filterSubjectId),
      difficulty: filterDiff || undefined,
      search: filterSearch.trim() || undefined,
      limit: pageSize,
      offset: page * pageSize
    }),
    [filterSubjectId, filterDiff, filterSearch, page]
  );

  const listQuery = useQuery({
    queryKey: ["question-bank", params],
    queryFn: () => listQuestionBank(params),
    enabled: canEdit,
    placeholderData: (prev) => prev
  });

  const subjects = subjectsQuery.data ?? [];
  const questions = listQuery.data?.items ?? [];
  const total = listQuery.data?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const safePage = Math.min(page, pageCount - 1);
  const activeSubjects = subjects.filter((s) => s.is_active);

  useEffect(() => {
    if (canEdit && page !== safePage) setPage(safePage);
  }, [canEdit, page, safePage]);

  useEffect(() => {
    setSelectedIds([]);
    setSelectAllMatching(false);
  }, [filterSubjectId, filterDiff, filterSearch, page]);

  const pageIds = useMemo(() => questions.map((q) => q.id), [questions]);
  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);
  const allOnPageSelected =
    pageIds.length > 0 && pageIds.every((id) => selectAllMatching || selectedSet.has(id));
  const someOnPageSelected =
    !allOnPageSelected && pageIds.some((id) => selectedSet.has(id));

  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = someOnPageSelected;
    }
  }, [someOnPageSelected]);

  const selectedCount = selectAllMatching ? total : selectedIds.length;

  const toggleAllOnPage = () => {
    setBulkMsg(null);
    if (allOnPageSelected) {
      setSelectedIds([]);
      setSelectAllMatching(false);
    } else {
      setSelectedIds(pageIds);
      setSelectAllMatching(false);
    }
  };

  const toggleOne = (id: number) => {
    setBulkMsg(null);
    if (selectAllMatching) {
      setSelectAllMatching(false);
      setSelectedIds(pageIds.filter((x) => x !== id));
      return;
    }
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const delQMut = useMutation({
    mutationFn: deleteBankQuestion,
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["question-bank"] });
    }
  });

  const bulkDelMut = useMutation({
    mutationFn: () =>
      selectAllMatching
        ? bulkDeleteBankQuestions({
            delete_all_matching: true,
            subject_id: filterSubjectId === "" ? undefined : Number(filterSubjectId),
            difficulty: filterDiff || undefined,
            search: filterSearch.trim() || undefined
          })
        : bulkDeleteBankQuestions({ ids: selectedIds }),
    onSuccess: async (res) => {
      setSelectedIds([]);
      setSelectAllMatching(false);
      await qc.invalidateQueries({ queryKey: ["question-bank"] });
      if (res.skipped_in_use.length > 0) {
        setBulkMsg({
          text: `${res.deleted} sual silindi (${res.skipped_in_use.length} sual imtahanda istifadə olunduğu üçün silinmədi).`,
          tone: "err"
        });
      } else {
        setBulkMsg({ text: `${res.deleted} sual silindi.`, tone: "ok" });
      }
    },
    onError: (e) => setBulkMsg({ text: getApiErrorMessage(e), tone: "err" })
  });

  const approveMut = useMutation({
    mutationFn: (q: BankQuestion) => updateBankQuestion(q.id, { metadata: { ...q.metadata_json, status: "approved" } }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["question-bank"] });
    }
  });

  if (!canEdit) {
    return (
      <div className="page-container">
        <PageHeader
          title="Sual bazası"
          subtitle="Bu bölməyə yalnız menecer və administrator daxil ola bilər."
        />
      </div>
    );
  }

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Sual bazası"
        subtitle="Sualları axtarın və redaktə edin. Yeni sual ayrı səhifədə yaradılır."
        action={
          <>
            <Button type="button" variant="secondary" onClick={() => setSubjectsOpen(true)}>
              Fənnlər
            </Button>
            <Button type="button" onClick={() => navigate("/question-bank/new")}>
              Yeni sual
            </Button>
          </>
        }
      />

      {subjectsOpen ? <SubjectsModal onClose={() => setSubjectsOpen(false)} /> : null}

      <div className="space-y-3">
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            className={`${inputClass} !mt-0 sm:min-w-0 sm:flex-1`}
            type="search"
            placeholder="Axtarış"
            value={searchDraft}
            onChange={(e) => setSearchDraft(e.target.value)}
            aria-label="Axtarış"
          />
          <div className="grid grid-cols-2 gap-2 sm:w-[min(100%,28rem)] sm:shrink-0">
            <div className="min-w-0">
              <select
                className={`${inputClass} !mt-0`}
                value={filterSubjectId === "" ? "" : String(filterSubjectId)}
                onChange={(e) => {
                  setFilterSubjectId(e.target.value === "" ? "" : Number(e.target.value));
                  setPage(0);
                }}
                aria-label="Fənn"
              >
                <option value="">Bütün fənlər</option>
                {activeSubjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                    {s.short_code ? ` (${s.short_code})` : ""}
                  </option>
                ))}
              </select>
              {activeSubjects.length === 0 ? (
                <button
                  type="button"
                  className="mt-1 text-[13px] font-medium text-[#007aff]"
                  onClick={() => setSubjectsOpen(true)}
                >
                  Fənn yarat
                </button>
              ) : null}
            </div>
            <select
              className={`${inputClass} !mt-0`}
              value={filterDiff}
              onChange={(e) => {
                setFilterDiff(e.target.value);
                setPage(0);
              }}
              aria-label="Çətinlik"
            >
              <option value="">Bütün çətinliklər</option>
              <option value="easy">Asan</option>
              <option value="medium">Orta</option>
              <option value="hard">Çətin</option>
            </select>
          </div>
        </div>

        {bulkMsg ? (
          <p className={`text-[13px] ${bulkMsg.tone === "err" ? "text-[#d70015]" : "text-[#248a3d]"}`}>
            {bulkMsg.text}
          </p>
        ) : null}

        <div className={hig.grouped}>
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-3">
              <label className="inline-flex cursor-pointer items-center gap-2 text-[13px] font-medium text-[#1d1d1f]">
                <input
                  ref={selectAllRef}
                  type="checkbox"
                  className="h-4 w-4 rounded border-slate-300 accent-[#007aff]"
                  checked={allOnPageSelected}
                  disabled={questions.length === 0}
                  onChange={toggleAllOnPage}
                />
                <span>Hamısını seç</span>
              </label>
              {selectedCount > 0 ? (
                <>
                  <button
                    type="button"
                    disabled={bulkDelMut.isPending}
                    className="rounded-[8px] bg-[#ff3b30] px-2.5 py-1 text-[12px] font-semibold text-white hover:bg-[#d70015] disabled:opacity-50"
                    onClick={() => {
                      const label = selectAllMatching
                        ? `Filtrə uyğun bütün ${total} sual silinsin?`
                        : `Seçilmiş ${selectedCount} sual silinsin?`;
                      if (window.confirm(label)) bulkDelMut.mutate();
                    }}
                  >
                    {bulkDelMut.isPending ? "Silinir…" : `Seçilənləri sil (${selectedCount})`}
                  </button>
                  <button
                    type="button"
                    className="text-[12px] font-medium text-[#6e6e73] hover:text-[#1d1d1f]"
                    onClick={() => {
                      setSelectedIds([]);
                      setSelectAllMatching(false);
                    }}
                  >
                    Seçimi ləğv et
                  </button>
                </>
              ) : null}
              {allOnPageSelected && !selectAllMatching && total > questions.length ? (
                <button
                  type="button"
                  className="text-[12px] font-semibold text-[#007aff] hover:underline"
                  onClick={() => setSelectAllMatching(true)}
                >
                  Bütün {total.toLocaleString("az-AZ")} sualı seç
                </button>
              ) : null}
            </div>
            <span className="text-[13px] tabular-nums text-[#6e6e73]">
              {total.toLocaleString("az-AZ")} nəticə
              {total > 0
                ? ` · ${safePage * pageSize + 1}–${Math.min((safePage + 1) * pageSize, total)}`
                : ""}
            </span>
          </div>
          {listQuery.isLoading && <p className={`${hig.row} px-4 py-6 text-[15px] text-[#6e6e73]`}>Yüklənir…</p>}
          {!listQuery.isLoading && questions.length === 0 && (
            <div className={`${hig.row} space-y-3 px-4 py-10 text-center`}>
              <p className="text-[15px] text-[#6e6e73]">Uyğun sual yoxdur.</p>
              <Link to="/question-bank/new" className="inline-block text-[15px] font-semibold text-[#007aff]">
                Yeni sual yarat
              </Link>
            </div>
          )}
          {questions.map((q) => {
            const stem = plainTextFromHtml(q.stem);
            const draft = q.metadata_json?.status === "draft";
            const isChecked = selectAllMatching || selectedSet.has(q.id);
            return (
              <div
                key={q.id}
                className={`${hig.row} flex cursor-pointer items-start justify-between gap-3 px-4 py-3 hover:bg-[#f2f2f7]/80 ${
                  isChecked ? "bg-[#007aff]/[0.05]" : ""
                }`}
                onClick={() => navigate(`/question-bank/${q.id}`)}
                role="button"
                tabIndex={0}
                onKeyDown={(ev) => {
                  if (ev.key === "Enter" || ev.key === " ") {
                    ev.preventDefault();
                    navigate(`/question-bank/${q.id}`);
                  }
                }}
              >
                <div className="flex min-w-0 items-start gap-3">
                  <input
                    type="checkbox"
                    aria-label={`Sual #${q.id} seç`}
                    className="mt-1 h-4 w-4 shrink-0 cursor-pointer rounded border-slate-300 accent-[#007aff]"
                    checked={isChecked}
                    onClick={(e) => e.stopPropagation()}
                    onChange={() => toggleOne(q.id)}
                  />
                  <div className="min-w-0">
                    <p className="truncate text-[15px] font-semibold text-[#1d1d1f]">
                      {stem.slice(0, 160)}
                      {stem.length > 160 ? "…" : ""}
                      {!stem.trim() ? `Sual #${q.id}` : ""}
                    </p>
                    <p className="mt-0.5 truncate text-[13px] text-[#6e6e73]">
                      {draft ? (
                        <span className="mr-1.5 rounded bg-[#fff4e5] px-1.5 py-0.5 text-[12px] font-semibold text-[#b25000]">Qaralama</span>
                      ) : null}
                      #{q.id}
                      {" · "}
                      {q.subject?.name ?? "Fənn yoxdur"}
                      {q.subject?.short_code ? ` (${q.subject.short_code})` : ""}
                      {" · "}
                      {diffLabels[q.difficulty] ?? q.difficulty}
                      {" · "}
                      {qtypeLabel(q.qtype)}
                      {" · "}
                      {q.points} xal
                    </p>
                  </div>
                </div>
                {draft ? (
                  <button
                    type="button"
                    className="shrink-0 text-[13px] font-medium text-[#007aff] disabled:opacity-40"
                    disabled={approveMut.isPending}
                    onClick={(e) => {
                      e.stopPropagation();
                      approveMut.mutate(q);
                    }}
                  >
                    Təsdiqlə
                  </button>
                ) : null}
                <button
                  type="button"
                  className="shrink-0 text-[13px] font-medium text-[#ff3b30]"
                  onClick={(e) => {
                    e.stopPropagation();
                    if (window.confirm(`Sual #${q.id} silinsin?`)) delQMut.mutate(q.id);
                  }}
                >
                  Sil
                </button>
              </div>
            );
          })}
          {total > pageSize ? (
            <div className={`${hig.row} flex items-center justify-between gap-3 px-4 py-3`}>
              <button
                type="button"
                className="min-h-11 text-[15px] font-semibold text-[#007aff] disabled:opacity-40"
                disabled={safePage <= 0 || listQuery.isFetching}
                onClick={() => setPage((p) => Math.max(0, p - 1))}
              >
                Əvvəlki
              </button>
              <p className="text-[13px] tabular-nums text-[#6e6e73]">
                {safePage + 1} / {pageCount}
              </p>
              <button
                type="button"
                className="min-h-11 text-[15px] font-semibold text-[#007aff] disabled:opacity-40"
                disabled={safePage >= pageCount - 1 || listQuery.isFetching}
                onClick={() => setPage((p) => Math.min(pageCount - 1, p + 1))}
              >
                Növbəti
              </button>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
